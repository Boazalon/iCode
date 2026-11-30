"""Private experiment-only capture with no live CLI/model invocation."""

from contextlib import redirect_stdout
import difflib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from harness.tools import WorkspaceTools
from harness.workspace import Workspace

REPO = Path(__file__).resolve().parents[1]
MODULE = REPO / "docs/experiments/milestone5/combinations-2026-11-29-85wxjhl_/capture_recovery_next.py"
spec = importlib.util.spec_from_file_location("next_patch_capture_fixture", MODULE)
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)


class TestNextPatchCapture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.logs = self.root / "logs"
        self.logs.mkdir(mode=0o700)
        self.before = b"value = 1\n"
        self.target = self.workspace / "factorial.py"
        self.target.write_bytes(self.before)
        self.tools = WorkspaceTools(Workspace(str(self.workspace)))
        self.tools.read_file("factorial.py")
        self.raw = "".join(difflib.unified_diff(["value = 1\n"], ["value = 2\n"],
                                              fromfile="a/factorial.py", tofile="b/factorial.py"))[:-1]
        self.output = io.StringIO()

    def test_raw_snapshot_processed_bytes_and_permissions_are_exact(self):
        original = WorkspaceTools.apply_diff
        with redirect_stdout(self.output), patch("builtins.input", return_value="yes") as approval:
            with capture.capture_patches(self.workspace, self.logs) as session:
                result = self.tools.apply_diff("factorial.py", self.raw)
        self.assertIs(WorkspaceTools.apply_diff, original)
        self.assertEqual(result, {"status": "success", "path": "factorial.py"})
        self.assertEqual(self.target.read_bytes(), b"value = 2\n")
        approval.assert_called_once()
        attempt, = session.iterdir()
        self.assertEqual((attempt / "raw.diff").read_bytes(), self.raw.encode())
        self.assertEqual((attempt / "processed.diff").read_bytes(), (self.raw + "\n").encode())
        self.assertEqual((attempt / "source.snapshot").read_bytes(), self.before)
        metadata = json.loads((attempt / "metadata.json").read_text())
        self.assertEqual(metadata["source_sha256"], hashlib.sha256(self.before).hexdigest())
        self.assertEqual((metadata["status"], metadata["stage"]), ("success", "complete"))
        for directory in (session, attempt):
            self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
        self.assertTrue(all(path.stat().st_mode & 0o777 == 0o600 for path in attempt.iterdir()))
        self.assertFalse(session.is_relative_to(self.workspace))

    def test_rejected_patch_saves_git_stderr_and_never_changes_its_result(self):
        raw = self.raw.replace("-value = 1", "-value = 9")
        with redirect_stdout(self.output), patch("builtins.input") as approval:
            with capture.capture_patches(self.workspace, self.logs) as session:
                result = self.tools.apply_diff("factorial.py", raw)
        self.assertEqual(result["code"], "patch_failed")
        self.assertIn("recovery", result)
        approval.assert_not_called()
        attempt, = session.iterdir()
        self.assertIn("patch does not apply", (attempt / "git-stderr.txt").read_text())
        self.assertEqual((attempt / "raw.diff").read_bytes(), raw.encode())
        self.assertEqual(self.target.read_bytes(), self.before)

    def test_capture_failure_does_not_repeat_or_prevent_the_normal_action(self):
        with redirect_stdout(self.output), patch("builtins.input", return_value="yes") as approval:
            with patch.object(capture, "_private_write", side_effect=OSError("sensitive failure marker")):
                with capture.capture_patches(self.workspace, self.logs):
                    result = self.tools.apply_diff("factorial.py", self.raw)
        self.assertEqual(result["status"], "success")
        approval.assert_called_once()
        self.assertEqual(self.target.read_bytes(), b"value = 2\n")
        self.assertIn("capture warning", self.output.getvalue())
        self.assertNotIn("sensitive failure marker", self.output.getvalue())

    def test_limits_skip_exact_capture_without_truncation_or_edit_side_effects(self):
        for limit in ("MAX_DIFF_BYTES", "MAX_SOURCE_BYTES", "MAX_CAPTURE_BYTES", "MAX_ATTEMPTS"):
            with self.subTest(limit=limit):
                self.target.write_bytes(self.before)
                self.tools.read_file("factorial.py")
                with redirect_stdout(self.output), patch("builtins.input", return_value="yes"), patch.object(capture, limit, 0):
                    with capture.capture_patches(self.workspace, self.logs) as session:
                        self.assertEqual(self.tools.apply_diff("factorial.py", self.raw)["status"], "success")
                self.assertEqual(list(session.iterdir()), [])

    def test_other_workspace_and_other_paths_are_not_captured(self):
        (self.workspace / "other.py").write_bytes(self.before)
        self.tools.read_file("other.py")
        delta = self.raw.replace("factorial.py", "other.py")
        with redirect_stdout(self.output), patch("builtins.input", return_value="n"):
            with capture.capture_patches(self.workspace, self.logs) as session:
                self.assertEqual(self.tools.apply_diff("other.py", delta)["status"], "cancelled")
        self.assertEqual(list(session.iterdir()), [])
        other = self.root / "other-workspace"
        other.mkdir()
        (other / "factorial.py").write_bytes(self.before)
        tools = WorkspaceTools(Workspace(str(other)))
        tools.read_file("factorial.py")
        with redirect_stdout(self.output), patch("builtins.input", return_value="n"):
            with capture.capture_patches(self.workspace, self.logs) as session:
                self.assertEqual(tools.apply_diff("factorial.py", self.raw)["status"], "cancelled")
        self.assertEqual(list(session.iterdir()), [])

    def test_capture_paths_must_be_private_and_outside_workspace(self):
        public = self.root / "public"
        public.mkdir(mode=0o755)
        (self.root / "alias").symlink_to(self.logs, target_is_directory=True)
        for parent in (self.workspace, public, self.root / "alias"):
            with self.subTest(parent=parent), self.assertRaises(ValueError):
                with capture.capture_patches(self.workspace, parent):
                    self.fail("Unsafe capture entered")

    def test_editor_method_is_restored_after_interrupt(self):
        original = WorkspaceTools.apply_diff
        with self.assertRaises(KeyboardInterrupt):
            with capture.capture_patches(self.workspace, self.logs):
                raise KeyboardInterrupt()
        self.assertIs(WorkspaceTools.apply_diff, original)

    def test_next_launcher_is_single_use_and_does_not_contact_api_in_test(self):
        config = {"model": "offline/model", "max_model_calls": 12}
        with patch.object(capture, "RUN", self.root), patch.object(capture, "check_ready", return_value=config), \
                patch("sys.argv", ["capture_recovery_next.py"]), \
                patch.object(capture.runpy, "run_module") as launch, redirect_stdout(self.output):
            capture.main()
            self.assertEqual((self.logs / "recovery-next.started").stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                capture.main()
        launch.assert_called_once_with("harness.cli", run_name="__main__")

    def test_capture_completion_failure_does_not_repeat_successful_publication(self):
        original = capture._private_write
        def fail_metadata(path, value):
            if path.name == "metadata.json":
                raise OSError("private completion error")
            return original(path, value)
        with redirect_stdout(self.output), patch("builtins.input", return_value="yes") as approval, \
                patch.object(capture, "_private_write", side_effect=fail_metadata):
            with capture.capture_patches(self.workspace, self.logs):
                result = self.tools.apply_diff("factorial.py", self.raw)
        self.assertEqual(result["status"], "success")
        self.assertEqual(self.target.read_bytes(), b"value = 2\n")
        approval.assert_called_once()
        self.assertNotIn("private completion error", self.output.getvalue())

    def test_interrupted_approval_captures_original_attempt_and_keeps_source_unchanged(self):
        original = WorkspaceTools.apply_diff
        with redirect_stdout(self.output), patch("builtins.input", side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):
                with capture.capture_patches(self.workspace, self.logs) as session:
                    self.tools.apply_diff("factorial.py", self.raw)
        self.assertIs(WorkspaceTools.apply_diff, original)
        self.assertEqual(self.target.read_bytes(), self.before)
        attempt, = session.iterdir()
        self.assertEqual((attempt / "raw.diff").read_bytes(), self.raw.encode())
        metadata = json.loads((attempt / "metadata.json").read_text())
        self.assertEqual(metadata["status"], "interrupted_or_exception")

    def test_launch_guard_rejects_tampered_inputs_before_recording_or_cli(self):
        baseline = self.root / "baseline"
        baseline.mkdir()
        (baseline / "factorial.py").write_bytes(self.before)
        (self.root / "request.txt").write_text("Fixed request.\n")
        for folder in (baseline, self.workspace):
            (folder / "tests").mkdir()
            (folder / "tests/test_visible.py").write_text("# authored fixture\n")
        files = {path.relative_to(baseline).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                 for path in baseline.rglob("*.py")}
        config = {"model": "offline/model", "max_model_calls": 12, "prepared_files_sha256": files,
                  "request_sha256": hashlib.sha256((self.root / "request.txt").read_bytes()).hexdigest(),
                  "approved_harness_sha256": {}}
        (self.root / "next-recovery-run.json").write_text(json.dumps(config))
        with patch.object(capture, "RUN", self.root):
            self.assertEqual(capture.check_ready(), config)
            self.target.write_bytes(b"# changed\n")
            with patch("sys.argv", ["capture_recovery_next.py"]), \
                    patch.object(capture.runpy, "run_module") as launch, self.assertRaises(AssertionError):
                capture.main()
        launch.assert_not_called()
        self.assertFalse((self.logs / "recovery-next.started").exists())


if __name__ == "__main__":
    unittest.main()
