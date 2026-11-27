"""Acceptance tests for tools-only terminal LF normalization."""

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from harness.patch_editor import FilePatch
from harness.tools import WorkspaceTools, _normalize_final_diff_lf
from harness.workspace import Workspace


BEFORE = b"value = 1\nprint(value)\n"
AFTER = b"value = 2\nprint(value)\n"
VALID = "--- a/factorial.py\n+++ b/factorial.py\n@@ -1,2 +1,2 @@\n-value = 1\n+value = 2\n print(value)\n"
NOTICE = "Patch format normalization: added one final LF to the diff; source content was not changed."


class TestToolsDiffNormalization(unittest.TestCase):
    def test_only_one_lf_added_to_recognized_hunk_line_and_idempotent(self):
        for last in (" context  ", "+added\t ", "-removed", "\\ No newline at end of file"):
            with self.subTest(last=last):
                raw = "--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n" + last
                self.assertEqual(_normalize_final_diff_lf(raw), raw + "\n")
                self.assertEqual(_normalize_final_diff_lf(raw + "\n"), raw + "\n")

    def test_cr_crlf_empty_and_unrecognized_endings_are_unchanged(self):
        for raw in ("", "   ", "unrecognized text", VALID + "\n", VALID[:-1] + "\r",
                    VALID.replace("\n", "\r\n"), "@@ malformed @@\n context",
                    VALID + "bare source", VALID + "\tbare source", "--- a/x.py"):
            with self.subTest(raw=raw):
                self.assertEqual(_normalize_final_diff_lf(raw), raw)

    def test_tools_normalized_and_complete_diffs_equal_legacy_output_bytes(self):
        outcomes = []
        for mode in ("legacy", "tools_complete", "tools_missing_lf"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temporary:
                target = Path(temporary) / "factorial.py"
                target.write_bytes(BEFORE)
                workspace = Workspace(temporary)
                raw = VALID[:-1] if mode == "tools_missing_lf" else VALID

                def approve(prompt):
                    self.assertEqual(prompt, "Apply this patch? [y/N] ")
                    self.assertEqual(target.read_bytes(), BEFORE)
                    output.assert_any_call("Patch preview for factorial.py:\n" + VALID)
                    return "yes"

                with patch("builtins.print") as output, patch("builtins.input", side_effect=approve) as approval:
                    with patch("harness.patch_editor.subprocess.run", wraps=subprocess.run) as git:
                        if mode == "legacy":
                            self.assertTrue(FilePatch(workspace, "factorial.py").apply(raw))
                        else:
                            tools = WorkspaceTools(workspace)
                            tools.read_file("factorial.py")
                            self.assertEqual(tools.apply_diff("factorial.py", raw)["status"], "success")
                approval.assert_called_once()
                self.assertEqual(git.call_count, 2)
                for call in git.call_args_list:
                    self.assertEqual(call.kwargs["input"], VALID)
                    self.assertIn("--recount", call.args[0])
                notices = [call for call in output.call_args_list if call.args == (NOTICE,)]
                self.assertEqual(len(notices), int(mode == "tools_missing_lf"))
                outcomes.append(target.read_bytes())
        self.assertEqual(outcomes, [AFTER, AFTER, AFTER])

    def test_normalized_patch_still_can_be_cancelled(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "factorial.py"
            target.write_bytes(BEFORE)
            tools = WorkspaceTools(Workspace(temporary))
            tools.read_file("factorial.py")
            with patch("builtins.input", return_value="n") as approval, patch("builtins.print") as output:
                result = tools.apply_diff("factorial.py", VALID[:-1])
            self.assertEqual(result["status"], "cancelled")
            self.assertEqual(target.read_bytes(), BEFORE)
            approval.assert_called_once()
            output.assert_any_call(NOTICE)
            output.assert_any_call("Patch preview for factorial.py:\n" + VALID)

    def test_normalization_does_not_bypass_snapshot_check(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "factorial.py"
            target.write_bytes(BEFORE)
            tools = WorkspaceTools(Workspace(temporary))
            tools.read_file("factorial.py")
            changed = BEFORE + b"# external edit\n"
            target.write_bytes(changed)
            with patch("builtins.input") as approval, patch("builtins.print"):
                result = tools.apply_diff("factorial.py", VALID[:-1])
            self.assertEqual(result["code"], "source_changed")
            self.assertEqual(target.read_bytes(), changed)
            approval.assert_not_called()

    def test_supplied_eof_marker_is_preserved_without_adding_lf_to_source(self):
        complete = ("--- a/factorial.py\n+++ b/factorial.py\n@@ -1 +1 @@\n"
                    "-value = 1\n\\ No newline at end of file\n"
                    "+value = 2\n\\ No newline at end of file\n")
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "factorial.py"
            target.write_bytes(b"value = 1")
            tools = WorkspaceTools(Workspace(temporary))
            tools.read_file("factorial.py")
            with patch("builtins.input", return_value="yes"), patch("builtins.print") as output:
                result = tools.apply_diff("factorial.py", complete[:-1])
            self.assertEqual(result["status"], "success")
            self.assertEqual(target.read_bytes(), b"value = 2")
            output.assert_any_call("Patch preview for factorial.py:\n" + complete)

    def test_original_failed_captures_remain_rejected_without_synthesizing_edits(self):
        root = Path(__file__).resolve().parents[1] / "docs/experiments/milestone3/run-pNeIRP"
        # Pin the original rejected fixtures: later live captures may be valid.
        groups = ("patch-capture-_5zconbk", "patch-capture-bay2eody",
                  "patch-capture-r0vm5unb", "patch-capture-a75sevyo")
        captures = sorted(file for group in groups
                          for file in (root / group).glob("patch-*/diagnostics.json"))
        self.assertEqual(len(captures), 10)
        baseline = (root / "baseline.txt").read_bytes()
        for file in captures:
            with self.subTest(capture=file.parent.name), tempfile.TemporaryDirectory() as temporary:
                meta = json.loads(file.read_text())
                captured = file.parent / meta["response_file"]
                raw = captured.read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), meta["saved_sha256"])
                target = Path(temporary) / "factorial.py"
                target.write_bytes(baseline)
                tools = WorkspaceTools(Workspace(temporary))
                tools.read_file("factorial.py")
                with patch("builtins.print") as output, patch("builtins.input") as approval:
                    with patch("harness.patch_editor.subprocess.run", wraps=subprocess.run) as git:
                        result = tools.apply_diff("factorial.py", raw.decode("utf-8"))
                self.assertEqual(result["status"], "error")
                self.assertEqual(result["code"], "patch_failed")
                expected = raw if raw.endswith(b"\n") else raw + b"\n"
                for call in git.call_args_list:
                    self.assertEqual(call.kwargs["input"].encode("utf-8"), expected)
                notices = [call for call in output.call_args_list if call.args == (NOTICE,)]
                self.assertEqual(len(notices), int(not raw.endswith(b"\n")))
                self.assertEqual(target.read_bytes(), baseline)
                self.assertEqual(captured.read_bytes(), raw)
                approval.assert_not_called()
