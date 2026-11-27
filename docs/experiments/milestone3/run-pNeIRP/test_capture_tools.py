"""Offline tests for the temporary launcher; all writes use disposable folders."""

import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import Mock, patch

with patch("dotenv.load_dotenv"):
    from harness.tool_loop import run_tool_loop
    from harness.llm_client import API_URL

from harness.tools import WorkspaceTools
from harness.workspace import Workspace

SPEC = importlib.util.spec_from_file_location("temporary_capture", Path(__file__).with_name("capture_tools.py"))
launcher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(launcher)

BASE = b"value = 1\nprint(value)\n"
DIFF = "--- a/factorial.py\n+++ b/factorial.py\n@@ -1,2 +1,2 @@\n-value = 1\n+value = 2\n print(value)\n"


class TestTemporaryCapture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.workspace = self.root / "full"
        self.workspace.mkdir()
        self.target = self.workspace / "factorial.py"
        self.target.write_bytes(BASE)
        self.tools = WorkspaceTools(Workspace(str(self.workspace)))
        environment = patch.dict("os.environ", {"OPENROUTER_API_KEY": "test-key"}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        printer = patch("builtins.print")
        self.output = printer.start()
        self.addCleanup(printer.stop)

    def read_capture(self, session):
        attempts = list(session.iterdir())
        self.assertEqual(len(attempts), 1)
        attempt = attempts[0]
        metadata = json.loads((attempt / "diagnostics.json").read_text())
        return attempt, metadata, (attempt / metadata["response_file"]).read_bytes()

    def test_exact_bytes_metadata_and_private_permissions(self):
        original_result = {"status": "error", "code": "patch_failed"}
        with patch.object(WorkspaceTools, "apply_diff", return_value=original_result) as delegate:
            with launcher.capture_patches(self.workspace, self.root) as session:
                result = self.tools.apply_diff("factorial.py", DIFF)
        self.assertIs(result, original_result)
        delegate.assert_called_once_with(self.tools, "factorial.py", DIFF)
        attempt, metadata, saved = self.read_capture(session)
        self.assertEqual(saved, DIFF.encode())
        self.assertEqual(metadata["capture_status"], "exact")
        self.assertEqual(metadata["original_sha256"], hashlib.sha256(saved).hexdigest())
        self.assertEqual(metadata["saved_sha256"], metadata["original_sha256"])
        self.assertFalse(session.is_relative_to(self.workspace))
        for directory in (session, attempt):
            self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
        for file in attempt.iterdir():
            self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)

    def test_missing_final_lf_and_unicode_are_not_normalized(self):
        raw = DIFF.rstrip("\n") + " # שלום"
        with patch.object(WorkspaceTools, "apply_diff", return_value={"status": "error"}) as delegate:
            with launcher.capture_patches(self.workspace, self.root) as session:
                self.tools.apply_diff("factorial.py", raw)
        self.assertEqual(self.read_capture(session)[2], raw.encode())
        delegate.assert_called_once_with(self.tools, "factorial.py", raw)

    def test_redaction_never_changes_the_delegated_diff(self):
        raw = DIFF + "# test-key sk-or-v1-fake-secret Bearer confidential\n"
        with patch.object(WorkspaceTools, "apply_diff", return_value={"status": "error"}) as delegate:
            with launcher.capture_patches(self.workspace, self.root) as session:
                self.tools.apply_diff("factorial.py", raw)
        _, metadata, saved = self.read_capture(session)
        self.assertEqual(metadata["capture_status"], "redacted")
        self.assertNotEqual(metadata["original_sha256"], metadata["saved_sha256"])
        for secret in (b"test-key", b"sk-or-v1-fake-secret", b"confidential"):
            self.assertNotIn(secret, saved)
            self.assertNotIn(secret.decode(), str(self.output.call_args_list))
        delegate.assert_called_once_with(self.tools, "factorial.py", raw)

    def test_other_paths_workspaces_and_symlinks_are_not_captured(self):
        other = self.root / "other"
        other.mkdir()
        other_tools = WorkspaceTools(Workspace(str(other)))
        with patch.object(WorkspaceTools, "apply_diff", return_value={"status": "error"}) as delegate:
            with launcher.capture_patches(self.workspace, self.root) as session:
                for path in ("other.py", "../factorial.py", str(self.target), "./factorial.py"):
                    self.tools.apply_diff(path, DIFF)
                other_tools.apply_diff("factorial.py", DIFF)
                self.target.unlink()
                outside = self.root / "outside.py"
                outside.write_bytes(BASE)
                self.target.symlink_to(outside)
                self.tools.apply_diff("factorial.py", DIFF)
        self.assertEqual(list(session.iterdir()), [])
        self.assertEqual(delegate.call_count, 6)
        self.assertEqual(outside.read_bytes(), BASE)

    def test_unique_sessions_and_attempts_preserve_previous_evidence(self):
        sentinel = self.root / "previous.log"
        sentinel.write_bytes(b"keep previous evidence")
        sessions = []
        with patch.object(WorkspaceTools, "apply_diff", return_value={"status": "error"}):
            for _ in range(2):
                with launcher.capture_patches(self.workspace, self.root) as session:
                    sessions.append(session)
                    self.tools.apply_diff("factorial.py", DIFF)
                    self.tools.apply_diff("factorial.py", DIFF + "\n")
                self.assertEqual(len(list(session.iterdir())), 2)
        self.assertNotEqual(*sessions)
        self.assertEqual(sentinel.read_bytes(), b"keep previous evidence")

    def test_capture_failure_warns_and_delegates_once_without_private_error(self):
        response = {"status": "cancelled", "path": "factorial.py"}
        with patch.object(WorkspaceTools, "apply_diff", return_value=response) as delegate:
            with patch("harness.diagnostics.save_model_response", side_effect=OSError("/private/path test-key")):
                with launcher.capture_patches(self.workspace, self.root):
                    result = self.tools.apply_diff("factorial.py", DIFF)
        self.assertIs(result, response)
        delegate.assert_called_once_with(self.tools, "factorial.py", DIFF)
        displayed = str(self.output.call_args_list)
        self.assertIn("Capture warning", displayed)
        self.assertNotIn("/private/path", displayed)
        self.assertNotIn("test-key", displayed)

    def test_restore_method_after_interruption(self):
        original = WorkspaceTools.apply_diff
        with self.assertRaises(KeyboardInterrupt):
            with launcher.capture_patches(self.workspace, self.root):
                self.assertIsNot(WorkspaceTools.apply_diff, original)
                raise KeyboardInterrupt
        self.assertIs(WorkspaceTools.apply_diff, original)

    def test_capture_inside_workspace_rejected(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            with launcher.capture_patches(self.workspace, self.workspace):
                self.fail("must not enter")

    def run_mock_loop(self, baseline, diff, answer):
        self.target.write_bytes(baseline)
        replies = iter([
            {"role": "assistant", "content": None, "tool_calls": [{"id": "read_1", "type": "function", "function": {
                "name": "read_file", "arguments": json.dumps({"path": "factorial.py"})}}]},
            {"role": "assistant", "content": None, "tool_calls": [{"id": "edit_1", "type": "function", "function": {
                "name": "apply_diff", "arguments": json.dumps({"path": "factorial.py", "diff": diff})}}]},
            {"role": "assistant", "content": "Finished."},
        ])
        sent = []

        def respond(url, **kwargs):
            self.assertEqual(url, API_URL)  # Any unexpected tracing request fails.
            sent.append(copy.deepcopy(kwargs["json"]))
            message = next(replies)
            response = Mock(ok=True, status_code=200)
            response.json.return_value = {"choices": [{"message": message,
                "finish_reason": "tool_calls" if message.get("tool_calls") else "stop"}]}
            return response

        def approve(prompt):
            self.assertEqual(prompt, "Apply this patch? [y/N] ")
            self.assertEqual(self.target.read_bytes(), baseline)
            self.assertTrue(any("Patch preview" in str(call) for call in self.output.call_args_list))
            return answer

        with launcher.capture_patches(self.workspace, self.root) as session:
            with patch("harness.llm_client.requests.post", side_effect=respond) as http:
                with patch("builtins.input", side_effect=approve) as approval:
                    run = run_tool_loop("mock/model", "Offline replay", Workspace(str(self.workspace)), max_model_calls=4)
        self.assertEqual(http.call_count, 3)
        self.assertEqual(run.model_calls, 3)
        self.assertEqual(run.stop_reason, "model_finished")
        self.assertEqual(self.read_capture(session)[2], diff.encode("utf-8"))
        self.assertEqual(sent[2]["messages"][-1]["tool_call_id"], "edit_1")
        return run, approval.call_count, json.loads(sent[2]["messages"][-1]["content"])

    def test_m2_patch_replay_through_tools_keeps_preview_and_approval(self):
        m2 = launcher.REPOSITORY / "docs/experiments/milestone2/integration-filepatch-recount-jjdy9mbb"
        baseline = (m2 / "baseline.txt").read_bytes()
        diff = (m2 / "model-response.original.diff").read_bytes().decode("utf-8")
        run, approvals, result = self.run_mock_loop(baseline, diff, "yes")
        self.assertTrue(run.patch_applied)
        self.assertEqual(approvals, 1)
        self.assertEqual(result["status"], "success")
        self.assertEqual(self.target.read_bytes(), (m2 / "factorial.py").read_bytes())

    def test_cancelled_patch_keeps_source(self):
        run, approvals, result = self.run_mock_loop(BASE, DIFF, "n")
        self.assertTrue(run.patch_cancelled)
        self.assertFalse(run.patch_applied)
        self.assertEqual(approvals, 1)
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual(self.target.read_bytes(), BASE)

    def test_failed_patch_is_saved_before_git_rejection(self):
        malformed = DIFF.replace(" print(value)", "print(value)")
        run, approvals, result = self.run_mock_loop(BASE, malformed, "yes")
        self.assertFalse(run.patch_applied)
        self.assertEqual(approvals, 0)
        self.assertEqual(result["code"], "patch_failed")
        self.assertEqual(result["stage"], "git_check")
        self.assertEqual(self.target.read_bytes(), BASE)

    def test_capture_keeps_raw_diff_while_tools_normalizes_and_applies(self):
        run, approvals, result = self.run_mock_loop(BASE, DIFF[:-1], "yes")
        self.assertTrue(run.patch_applied)
        self.assertEqual(approvals, 1)
        self.assertEqual(result["status"], "success")
        self.assertEqual(self.target.read_bytes(), b"value = 2\nprint(value)\n")
        self.output.assert_any_call("Patch format normalization: added one final LF to the diff; source content was not changed.")

    def test_launcher_keeps_cli_input_and_fixed_experiment_arguments(self):
        run_dir = self.root / "experiment"
        run_dir.mkdir()
        full = run_dir / "full"
        full.mkdir()
        (full / "factorial.py").write_bytes(BASE)
        original_argv = ["capture_tools.py"]
        original_input = __import__("builtins").input

        def fake_cli(*args, **kwargs):
            import sys
            self.assertEqual(args, ("harness.cli",))
            self.assertEqual(kwargs, {"run_name": "__main__"})
            self.assertEqual(sys.argv, ["harness.cli", "--mode", "tools", "--model", "qwen/qwen3-coder-next",
                                       "--workspace", str(full), "--max-model-calls", "4"])
            self.assertIs(__import__("builtins").input, original_input)

        with patch.object(launcher, "RUN_DIRECTORY", run_dir), patch.object(launcher, "BASELINE_SHA256", hashlib.sha256(BASE).hexdigest()):
            with patch("sys.argv", original_argv), patch.object(launcher.runpy, "run_module", side_effect=fake_cli) as cli:
                launcher.main()
                self.assertIs(__import__("sys").argv, original_argv)
                cli.assert_called_once()

    def test_launcher_refuses_changed_demo_before_starting_cli(self):
        run_dir = self.root / "experiment"
        (run_dir / "full").mkdir(parents=True)
        (run_dir / "full/factorial.py").write_bytes(b"changed")
        with patch.object(launcher, "RUN_DIRECTORY", run_dir), patch("sys.argv", ["capture_tools.py"]):
            with patch.object(launcher.runpy, "run_module") as cli:
                with self.assertRaisesRegex(SystemExit, "baseline"):
                    launcher.main()
                cli.assert_not_called()
