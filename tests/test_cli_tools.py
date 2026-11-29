import copy
import difflib
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

with patch("dotenv.load_dotenv"):
    from harness.cli import main

from test_tool_loop import BEFORE, AFTER, assistant, call, patch_call
from runner_fixtures import passed_test_run


class TestCLITools(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.demo = self.root / "demo"
        self.demo.mkdir()
        (self.demo / "tests").mkdir()
        self.target = self.demo / "factorial.py"
        self.target.write_bytes(BEFORE)
        runner = patch("harness.tools.run_demo_tests", side_effect=passed_test_run)
        runner.start()
        self.addCleanup(runner.stop)
        env = patch.dict("os.environ", {"OPENROUTER_API_KEY": "test-key"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        http = patch("harness.llm_client.requests.post")
        self.post = http.start()
        self.addCleanup(http.stop)
        self.sent = []
        self.output = io.StringIO()

    def queue(self, *messages):
        replies = iter(messages)

        def respond(*args, **kwargs):
            self.sent.append(copy.deepcopy(kwargs["json"]))
            message = next(replies)
            response = Mock(ok=True, status_code=200)
            response.json.return_value = {"choices": [{
                "finish_reason": "tool_calls" if message.get("tool_calls") else "stop",
                "message": message}]}
            return response

        self.post.side_effect = respond

    def run_cli(self, *, limit="5", answers=None, workspace=None, extra=()):
        args = ["icode", "--mode", "tools", "--model", "test/model", "--workspace",
                str(workspace or self.demo), "--max-model-calls", limit, *extra]
        with patch("sys.argv", args), redirect_stdout(self.output):
            with patch("builtins.input", side_effect=answers or ["Update factorial.py."]) as user_input:
                main()
        return self.output.getvalue(), user_input

    def tearDown(self):
        self.assertEqual(list(self.demo.rglob(".icode-patch-*")), [])

    def test_full_cycle_displays_request_before_preview_and_actual_edit(self):
        self.queue(assistant(call()), assistant(patch_call()), assistant())

        def respond(prompt):
            if prompt == "You > ":
                return "Update factorial.py."
            self.assertEqual(prompt, "Apply this patch? [y/N] ")
            shown = self.output.getvalue()
            self.assertLess(shown.index("Tool requested: apply_diff"), shown.index("Patch preview"))
            self.assertEqual(self.target.read_bytes(), BEFORE)
            return "yes"

        output, user_input = self.run_cli(answers=respond)
        self.assertEqual(self.target.read_bytes(), AFTER)
        self.assertEqual(user_input.call_count, 2)
        for line in ("Welcome to iCode!", "Tool requested: read_file", "Tool result: read_file -> success",
                     "Tool result: apply_diff -> applied", "Model call limit: 5", "Model calls made: 3",
                     "Stop reason: model_finished", "Patch applied: yes", "Patch cancelled: no",
                     "Verification: passed"):
            self.assertIn(line, output)

    def test_cancellation_is_visible_and_file_unchanged(self):
        self.queue(assistant(call()), assistant(patch_call()), assistant())
        output, _ = self.run_cli(answers=["Update factorial.py.", "n"])
        for line in ("Tool result: apply_diff -> cancelled", "Patch applied: no", "Patch cancelled: yes"):
            self.assertIn(line, output)
        self.assertEqual(self.target.read_bytes(), BEFORE)

    def test_limit_one_displays_local_results_without_second_request(self):
        self.queue(assistant(call()))
        output, _ = self.run_cli(limit="1")
        self.assertIn("Tool result: read_file -> success", output)
        self.assertIn("Model call limit: 1", output)
        self.assertIn("Model calls made: 1", output)
        self.assertIn("Stop reason: call_limit", output)
        self.assertIn("not sent in another model call", output)
        self.post.assert_called_once()

    def test_api_error_displays_summary_without_provider_details_or_keys(self):
        response = self.post.return_value
        response.ok = False
        response.status_code = 429
        response.json.return_value = {"error": {"message": "test-key private sentinel"}}
        output, _ = self.run_cli()
        self.assertIn("Model calls made: 1", output)
        self.assertIn("Stop reason: api_error", output)
        self.assertIn("Patch applied: no", output)
        self.assertNotIn("test-key", output)
        self.assertNotIn("private sentinel", output)
        self.post.assert_called_once()

    def test_protocol_error_displays_summary_without_dispatch(self):
        self.queue(assistant(call(), call()))
        output, _ = self.run_cli()
        self.assertIn("Stop reason: protocol_error", output)
        self.assertIn("Model calls made: 1", output)
        self.assertNotIn("Tool requested:", output)
        self.assertEqual(self.target.read_bytes(), BEFORE)

    def test_outside_workspace_is_blocked_and_tool_error_is_visible(self):
        outside = self.root / "outside.py"
        outside.write_text("# outside private sentinel\n")
        self.queue(assistant(call(arguments={"path": "../outside.py"})), assistant())
        output, _ = self.run_cli()
        self.assertIn("Tool result: read_file -> error (invalid_path)", output)
        self.assertNotIn("outside private sentinel", output)
        self.assertNotIn("outside private sentinel", json.dumps(self.sent))
        self.assertEqual(outside.read_text(), "# outside private sentinel\n")

    def test_no_automatic_file_read_or_source_in_initial_prompt(self):
        self.queue(assistant())
        with patch("harness.workspace.Workspace.read_file", side_effect=AssertionError("automatic read")):
            with patch("harness.tools.FilePatch", side_effect=AssertionError("automatic capture")):
                output, _ = self.run_cli()
        self.assertNotIn(BEFORE.decode(), json.dumps(self.sent[0]))
        self.assertNotIn("Tool requested:", output)
        self.assertIn("Patch applied: no", output)

    def test_no_initial_file_is_required_if_model_does_not_request_it(self):
        self.target.unlink()
        self.queue(assistant())
        output, _ = self.run_cli()
        self.assertIn("Stop reason: model_finished", output)
        self.assertFalse(self.target.exists())

    def test_workspace_is_user_selected_and_cannot_be_overridden(self):
        other = self.root / "other"
        other.mkdir()
        (other / "factorial.py").write_bytes(BEFORE)
        self.queue(assistant(call(arguments={"path": "factorial.py", "workspace": str(other)})), assistant())
        output, _ = self.run_cli()
        self.assertIn("error (invalid_arguments)", output)
        self.assertEqual(self.target.read_bytes(), BEFORE)
        self.assertEqual((other / "factorial.py").read_bytes(), BEFORE)

    def test_unknown_tool_and_final_text_cannot_leak_sensitive_data(self):
        final = assistant()
        final["content"] = "private final sentinel test-key"
        self.queue(assistant(call("test-key", "test-key\x1b[2J")), final)
        output, _ = self.run_cli()
        self.assertIn("Tool requested: unknown_tool", output)
        self.assertIn("error (unknown_tool)", output)
        self.assertNotIn("test-key", output)
        self.assertNotIn("private final sentinel", output)
        self.assertNotIn("\x1b", output)

    def test_preview_redacts_key_while_original_diff_is_applied(self):
        updated = AFTER + b"# test-key\n"
        diff = "".join(difflib.unified_diff(
            BEFORE.decode().splitlines(keepends=True), updated.decode().splitlines(keepends=True),
            fromfile="a/factorial.py", tofile="b/factorial.py"))
        edit = call("edit", "apply_diff", {"path": "factorial.py", "diff": diff})
        self.queue(assistant(call(), edit), assistant())
        output, _ = self.run_cli(answers=["Update factorial.py.", "yes"])
        self.assertEqual(self.target.read_bytes(), updated)
        self.assertIn("[REDACTED]", output)
        self.assertNotIn("test-key", output)

    def test_missing_key_and_invalid_workspace_display_zero_attempts(self):
        with patch.dict("os.environ", {}, clear=True):
            output, _ = self.run_cli()
        self.assertIn("Model calls made: 0", output)
        self.assertIn("Stop reason: api_error", output)
        self.output = io.StringIO()
        output, _ = self.run_cli(workspace=self.root / "missing")
        self.assertIn("Model call limit: 5", output)
        self.assertIn("Model calls made: 0", output)
        self.assertIn("Stop reason: workspace_error", output)
        self.post.assert_not_called()

    def test_invalid_limits_rejected_before_input(self):
        for limit in ("0", "-1", "1.5", "bad"):
            with self.subTest(limit=limit), patch("sys.stderr"):
                with self.assertRaises(SystemExit) as caught:
                    self.run_cli(limit=limit)
                self.assertEqual(caught.exception.code, 2)
        self.post.assert_not_called()

    def test_legacy_diagnostics_flag_is_explicitly_rejected_in_tools_mode(self):
        with patch("sys.stderr"), self.assertRaises(SystemExit) as caught:
            self.run_cli(extra=("--diagnostics",))
        self.assertEqual(caught.exception.code, 2)
        self.post.assert_not_called()
        self.assertEqual(list(self.demo.glob(".icode-diagnostics-*")), [])

    def test_existing_loop_interrupt_is_presented_without_new_cancellation_logic(self):
        self.post.side_effect = KeyboardInterrupt()
        output, _ = self.run_cli()
        self.assertIn("Stop reason: user_interrupted", output)
        self.assertIn("Model calls made: 1", output)

    def test_user_labels_are_redacted_and_terminal_controls_escaped(self):
        private_workspace = self.root / "test-key"
        private_workspace.mkdir()
        self.queue(assistant())
        output, _ = self.run_cli(workspace=private_workspace,
                                 extra=("--model", "test-key\x1b[2J"))
        self.assertNotIn("test-key", output)
        self.assertNotIn("\x1b", output)
        self.assertIn("[REDACTED]", output)
