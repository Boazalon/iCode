import copy
import difflib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

with patch("dotenv.load_dotenv"):
    from harness.cli import main
    from harness.llm_client import API_URL

from harness.diagnostics import patch_failure_reason
from harness.tools import WorkspaceTools
from harness.tracing import RESPAN_URL
from harness.workspace import Workspace


BEFORE = b"value = 1\nprint(value)\n"
AFTER = b"value = 2\nprint(value)\n"
DIFF = "".join(difflib.unified_diff(
    BEFORE.decode().splitlines(keepends=True), AFTER.decode().splitlines(keepends=True),
    fromfile="a/factorial.py", tofile="b/factorial.py"))


class TestPatchFailureDiagnostics(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        from runner_fixtures import passed_test_run
        runner = patch("harness.tools.run_demo_tests", side_effect=passed_test_run)
        runner.start()
        self.addCleanup(runner.stop)
        (self.root / "tests").mkdir()
        self.target = self.root / "factorial.py"
        self.target.write_bytes(BEFORE)
        self.tools = WorkspaceTools(Workspace(str(self.root)))
        self.tools.read_file("factorial.py")
        env = patch.dict("os.environ", {"OPENROUTER_API_KEY": "router-secret",
                                        "RESPAN_API_KEY": "trace-secret"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        approval = patch("builtins.input", return_value="yes")
        self.approval = approval.start()
        self.addCleanup(approval.stop)
        output = patch("builtins.print")
        self.output = output.start()
        self.addCleanup(output.stop)

    def tearDown(self):
        self.assertEqual(list(self.root.rglob(".icode-patch-*")), [])

    def apply(self, diff=DIFF):
        return self.tools.apply_diff("factorial.py", diff)

    def test_real_corrupt_patch_reports_git_line_and_preserves_source(self):
        result = self.apply(DIFF.replace(" print(value)", "print(value)").rstrip("\n"))
        self.assertEqual(set(result), {"status", "code", "message", "stage", "recovery"})
        self.assertEqual((result["status"], result["code"], result["stage"]),
                         ("error", "patch_failed", "git_check"))
        self.assertRegex(result["message"], r"Git: corrupt patch at diff line [0-9]+\.")
        self.assertEqual(self.target.read_bytes(), BEFORE)
        self.approval.assert_not_called()

    def test_real_wrong_context_has_source_line_without_path(self):
        result = self.apply(DIFF.replace(" print(value)", " print(missing_context)"))
        self.assertEqual(result["stage"], "git_check")
        self.assertIn("context does not match", result["message"])
        self.assertIn("does not apply", result["message"])
        self.assertNotIn("factorial.py", result["message"])
        self.assertNotIn("missing_context", result["message"])
        self.assertEqual(self.target.read_bytes(), BEFORE)

    def test_header_failure_explains_required_header_format(self):
        result = self.apply(DIFF.replace("+++ b/factorial.py", "+++ b/other.py"))
        self.assertEqual(result["stage"], "headers")
        self.assertEqual(result["message"], "Patch must modify only the allowed file using +++ b/ headers")
        self.assertEqual(self.target.read_bytes(), BEFORE)
        self.approval.assert_not_called()

    def test_invalid_python_reports_syntax_without_candidate_contents(self):
        candidate = b"value = (PRIVATE_SOURCE\nprint(value)\n"
        diff = "".join(difflib.unified_diff(
            BEFORE.decode().splitlines(keepends=True), candidate.decode().splitlines(keepends=True),
            fromfile="a/factorial.py", tofile="b/factorial.py"))
        result = self.apply(diff)
        self.assertEqual(result["stage"], "syntax_check")
        self.assertIn("invalid Python syntax", result["message"])
        self.assertNotIn("PRIVATE_SOURCE", str(result))
        self.assertEqual(self.target.read_bytes(), BEFORE)
        self.approval.assert_not_called()

    def test_git_apply_failure_after_check_reports_reason_without_publishing(self):
        replies = [subprocess.CompletedProcess([], 0, "", ""),
                   subprocess.CompletedProcess([], 1, "", "error: corrupt patch at line 7\n")]
        with patch("harness.patch_editor.subprocess.run", side_effect=replies):
            result = self.apply()
        self.assertEqual(result["stage"], "git_apply")
        self.assertEqual(result["message"], "Git: corrupt patch at diff line 7.")
        self.assertEqual(self.target.read_bytes(), BEFORE)
        self.approval.assert_not_called()

    def test_filesystem_failure_omits_paths_environment_and_private_exception(self):
        private = "/Users/private/account\nPRIVATE_SOURCE\nENV_SECRET=value router-secret trace-secret"
        with patch("harness.patch_editor.tempfile.TemporaryDirectory", side_effect=PermissionError(private)):
            result = self.apply()
        self.assertEqual(result["stage"], "temporary_copy")
        self.assertIn("permission denied", result["message"])
        for token in ("/Users/", "PRIVATE_SOURCE", "ENV_SECRET", "router-secret", "trace-secret"):
            self.assertNotIn(token, str(result))
        self.assertEqual(self.target.read_bytes(), BEFORE)

    def test_replacement_and_eof_failures_have_safe_actionable_reasons(self):
        with patch("harness.patch_editor.os.replace", side_effect=PermissionError("PRIVATE_SOURCE")):
            result = self.apply()
        self.assertEqual(result["stage"], "replace")
        self.assertIn("Could not replace", result["message"])
        self.assertEqual(self.target.read_bytes(), BEFORE)
        self.approval.side_effect = EOFError("PRIVATE_SOURCE")
        result = self.apply()
        self.assertEqual(result["stage"], "approval")
        self.assertIn("approval input is unavailable", result["message"])
        self.assertNotIn("PRIVATE_SOURCE", result["message"])
        self.assertEqual(self.target.read_bytes(), BEFORE)

    def test_git_missing_and_timeout_keep_the_existing_useful_reason(self):
        for error, reason in ((FileNotFoundError(), "Git is not available"),
                              (subprocess.TimeoutExpired(["git"], 5), "timed out")):
            with self.subTest(reason=reason):
                with patch("harness.patch_editor.subprocess.run", side_effect=error):
                    result = self.apply()
                self.assertEqual(result["stage"], "git_check")
                self.assertIn(reason, result["message"])
                self.assertEqual(self.target.read_bytes(), BEFORE)

    def test_git_context_keys_private_paths_and_environment_lines_never_escape(self):
        stderr = (
            "error: while searching for:\nPRIVATE_SOURCE router-secret trace-secret\n"
            "ENV_SECRET=private\nAuthorization: Bearer private\n"
            "error: patch failed: /Users/private/project/file.py:12\n"
            "error: /Users/private/project/file.py: patch does not apply\n"
            "error: corrupt patch at line 7\n"
        )
        reason = patch_failure_reason(RuntimeError(stderr), "git_check", stderr)
        self.assertIn("source line 12", reason)
        self.assertIn("diff line 7", reason)
        for token in ("PRIVATE_SOURCE", "router-secret", "trace-secret", "/Users/", "file.py",
                      "ENV_SECRET", "Authorization", "Bearer"):
            self.assertNotIn(token, reason)
        self.assertLessEqual(len(reason), 600)

    def test_unknown_git_errors_and_exception_messages_fail_closed(self):
        secret = "private file contents /tmp/private router-secret trace-secret\x1b[2J"
        for stderr in (None, secret, "error: " + secret):
            with self.subTest(stderr=stderr):
                reason = patch_failure_reason(RuntimeError(secret), "git_check", stderr)
                self.assertIn("Git", reason)
                for token in ("private", "/tmp/", "router-secret", "trace-secret", "\x1b"):
                    self.assertNotIn(token, reason)

    def test_existing_redactor_is_applied_to_controlled_output(self):
        with patch.dict("os.environ", {"OPENROUTER_API_KEY": "corrupt", "RESPAN_API_KEY": "diff"}):
            reason = patch_failure_reason(ValueError(), "git_check", "error: corrupt patch at line 7")
        self.assertEqual(reason, "Git: [REDACTED] patch at [REDACTED] line 7.")

    def test_cli_and_model_receive_same_failure_but_respan_stays_metadata_only(self):
        malformed = DIFF.replace(" print(value)", "print(value)").rstrip("\n")
        self._run_cli_cycle([self._read(), self._edit(malformed), self._final()])
        failure = json.loads(self.sent[2]["messages"][-1]["content"])
        self.assertEqual(failure["code"], "patch_failed")
        self.assertIn("Missing final LF", failure["message"])
        read = json.loads(self.sent[1]["messages"][-1]["content"])
        self.assertIs(read["ends_with_newline"], True)
        self.assertEqual(read["content"].encode(), BEFORE)
        self.output.assert_any_call("Patch failure stage: " + failure["stage"])
        self.output.assert_any_call("Patch failure reason: " + failure["message"])
        trace_json = json.dumps(self.trace_payload)
        self.assertNotIn(failure["message"], trace_json)
        self.assertNotIn('"stage"', trace_json)
        self.assertNotIn("git_check", trace_json)
        self.assertNotIn("corrupt patch", trace_json)
        self.assertNotIn("ends_with_newline", trace_json)
        self.assertNotIn("Missing final LF", trace_json)
        self.assertEqual(self.target.read_bytes(), BEFORE)
        self.assertEqual(self.approval.call_count, 1)  # CLI request only, not patch approval.

    def test_valid_patch_after_failure_still_requires_approval_and_obeys_four_calls(self):
        malformed = DIFF.replace(" print(value)", "print(value)").rstrip("\n")
        self._run_cli_cycle([self._read(), self._edit(malformed), self._edit(DIFF), self._final()])
        self.assertEqual(self.target.read_bytes(), AFTER)
        self.assertEqual(self.approval.call_count, 2)
        self.assertEqual(self.approval.call_args.args, ("Apply this patch? [y/N] ",))
        self.output.assert_any_call("Model calls made: 4")
        self.output.assert_any_call("Patch applied: yes")
        self.output.assert_any_call("Stop reason: model_finished")

    def test_combined_structure_hints_reach_model_and_console_but_not_respan(self):
        malformed = DIFF.split("@@", 1)[1]
        malformed = "@@" + malformed.replace(" print(value)", "print(value)")
        self._run_cli_cycle([self._read(), self._edit(malformed), self._final()])
        failure = json.loads(self.sent[2]["messages"][-1]["content"])
        self.assertEqual(failure["code"], "patch_failed")
        self.assertEqual(failure["stage"], "headers")
        self.assertIn("'--- a/<path>' and '+++ b/<path>'", failure["message"])
        self.assertIn("Missing hunk line prefix", failure["message"])
        self.output.assert_any_call("Patch failure reason: " + failure["message"])
        trace = json.dumps(self.trace_payload)
        self.assertNotIn(failure["message"], trace)
        self.assertNotIn("Missing hunk", trace)
        self.assertEqual(self.target.read_bytes(), BEFORE)

    def _read(self):
        return {"role": "assistant", "content": None, "tool_calls": [{"id": "read1", "type": "function",
                "function": {"name": "read_file", "arguments": '{"path":"factorial.py"}'}}]}

    def _edit(self, diff):
        return {"role": "assistant", "content": None, "tool_calls": [{"id": "edit1", "type": "function",
                "function": {"name": "apply_diff", "arguments": json.dumps({"path": "factorial.py", "diff": diff})}}]}

    def _final(self):
        return {"role": "assistant", "content": "Finished."}

    def _run_cli_cycle(self, messages):
        replies = iter(messages)
        self.sent = []
        self.trace_payload = None

        def respond(url, **kwargs):
            response = Mock(status_code=200, ok=True)
            if url == API_URL:
                self.sent.append(copy.deepcopy(kwargs["json"]))
                message = next(replies)
                response.json.return_value = {"choices": [{"message": message,
                    "finish_reason": "tool_calls" if message.get("tool_calls") else "stop"}]}
            else:
                self.assertEqual(url, RESPAN_URL)
                self.trace_payload = kwargs["json"]
                response.status_code = 201
                response.json.return_value = {"success_count": len(kwargs["json"]["logs"]),
                                              "error_count": 0, "errors": []}
            return response

        self.approval.side_effect = ["Update factorial.py", "yes"]
        args = ["icode", "--mode", "tools", "--model", "test/model", "--workspace", str(self.root),
                "--max-model-calls", "4"]
        with patch("requests.post", side_effect=respond), patch("sys.argv", args):
            main()


if __name__ == "__main__":
    unittest.main()
