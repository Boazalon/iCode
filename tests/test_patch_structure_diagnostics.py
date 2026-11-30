"""Supplemental hints for rejected patches; Git remains the validator."""

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from harness.diagnostics import patch_failure_reason
from harness.tools import WorkspaceTools
from harness.workspace import Workspace


VALID = "--- a/factorial.py\n+++ b/factorial.py\n@@ -1,2 +1,2 @@\n-value = 1\n+value = 2\n print(value)\n"


class TestPatchStructureDiagnostics(unittest.TestCase):
    def reason(self, diff, stage="git_check"):
        return patch_failure_reason(ValueError(), stage, "error: corrupt patch at line 6", diff=diff)

    def test_three_exact_historical_diffs_report_multiple_issues_without_repair(self):
        root = Path(__file__).resolve().parents[1] / "docs/experiments/milestone3/run-pNeIRP"
        cases = (("patch-001-dnk0ok0y", "headers", "4, 10, 67"),
                 ("patch-002-puh1ildg", "headers", "4, 10, 33, 44"),
                 ("patch-003-0c98c_be", "git_check", "6, 12, 35, 46"))
        for folder, stage, numbers in cases:
            with self.subTest(folder=folder), tempfile.TemporaryDirectory() as temporary:
                capture = root / "patch-capture-_5zconbk" / folder
                metadata = json.loads((capture / "diagnostics.json").read_text())
                raw = (capture / metadata["response_file"]).read_bytes()
                self.assertEqual(metadata["capture_status"], "exact")
                self.assertEqual(hashlib.sha256(raw).hexdigest(), metadata["original_sha256"])
                target = Path(temporary) / "factorial.py"
                baseline = (root / "baseline.txt").read_bytes()
                target.write_bytes(baseline)
                tools = WorkspaceTools(Workspace(temporary))
                tools.read_file("factorial.py")
                with patch("builtins.input") as approval:
                    with patch("harness.patch_editor.subprocess.run", wraps=subprocess.run) as git:
                        result = tools.apply_diff("factorial.py", raw.decode("utf-8"))
                self.assertEqual(set(result), {"status", "code", "message", "stage", "recovery"})
                self.assertEqual((result["code"], result["stage"]), ("patch_failed", stage))
                self.assertIn("diff lines " + numbers, result["message"])
                self.assertIn("one space", result["message"])
                if stage == "headers":
                    self.assertIn("'--- a/<path>' and '+++ b/<path>'", result["message"])
                    self.assertIn("hunk at diff line 1", result["message"])
                    git.assert_not_called()
                else:
                    self.assertNotIn("Missing file headers", result["message"])
                    self.assertIn("Git: corrupt patch at diff line 6.", result["message"])
                    git.assert_called_once()
                    self.assertEqual(git.call_args.kwargs["input"].encode("utf-8"), raw)
                    self.assertIn("--recount", git.call_args.args[0])
                self.assertEqual(target.read_bytes(), baseline)
                approval.assert_not_called()
                self.assertEqual((capture / metadata["response_file"]).read_bytes(), raw)

    def test_one_missing_header_identifies_only_that_header(self):
        reason = self.reason(VALID.replace("+++ b/factorial.py\n", ""))
        self.assertIn("'+++ b/<path>'", reason)
        self.assertNotIn("'--- a/<path>'", reason)
        self.assertNotIn("Missing hunk line prefix", reason)

    def test_missing_final_lf_is_explicit_without_repair(self):
        raw = VALID[:-1]
        reason = self.reason(raw)
        self.assertIn("Missing final LF at the end of the diff", reason)
        self.assertIn("including the final line, with LF", reason)
        self.assertIn("does not add a newline to the source file", reason)
        self.assertIn("Git: corrupt patch at diff line 6.", reason)
        self.assertFalse(raw.endswith("\n"))
        self.assertNotIn("Missing final LF", self.reason(VALID))

    def test_final_lf_hint_does_not_depend_on_recognizable_hunk(self):
        self.assertIn("Missing final LF", self.reason("@@ malformed @@"))
        self.assertNotIn("Missing final LF", self.reason(""))
        self.assertNotIn("Missing final LF", self.reason("@@ malformed @@\n"))

    def test_both_captured_qwen_diffs_still_rejected_after_final_lf_normalization(self):
        root = Path(__file__).resolve().parents[1] / "docs/experiments/milestone3/run-pNeIRP"
        for folder, line in (("patch-001-lpp7aujp", 1), ("patch-002-eau1_5cv", 24)):
            with self.subTest(folder=folder), tempfile.TemporaryDirectory() as temporary:
                capture = root / "patch-capture-r0vm5unb" / folder
                metadata = json.loads((capture / "diagnostics.json").read_text())
                raw = (capture / metadata["response_file"]).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), metadata["original_sha256"])
                self.assertEqual(metadata["capture_status"], "exact")
                self.assertFalse(raw.endswith(b"\n"))
                baseline = (root / "baseline.txt").read_bytes()
                target = Path(temporary) / "factorial.py"
                target.write_bytes(baseline)
                tools = WorkspaceTools(Workspace(temporary))
                read = tools.read_file("factorial.py")
                self.assertIs(read["ends_with_newline"], False)
                self.assertEqual(read["content"].encode(), baseline)
                with patch("builtins.input") as approval, patch("builtins.print") as output:
                    with patch("harness.patch_editor.subprocess.run", wraps=subprocess.run) as git:
                        result = tools.apply_diff("factorial.py", raw.decode())
                self.assertEqual((result["code"], result["stage"]), ("patch_failed", "git_check"))
                self.assertNotIn("Missing final LF", result["message"])
                self.assertIn(f"context does not match at source line {line}.", result["message"])
                self.assertEqual(git.call_args.kwargs["input"].encode(), raw + b"\n")
                output.assert_called_once_with("Patch format normalization: added one final LF to the diff; source content was not changed.")
                git.assert_called_once()
                approval.assert_not_called()
                self.assertEqual(target.read_bytes(), baseline)

    def test_no_source_paths_secrets_or_control_sequences_are_echoed(self):
        supplied = "@@ -1 +1 @@\nPRIVATE_SOURCE /Users/private ENV_SECRET=router-secret trace-secret\x1b[2J\n"
        with patch.dict("os.environ", {"OPENROUTER_API_KEY": "router-secret", "RESPAN_API_KEY": "trace-secret"}):
            reason = self.reason(supplied)
        self.assertIn("diff lines 2", reason)
        for forbidden in ("PRIVATE_SOURCE", "/Users/", "ENV_SECRET", "router-secret", "trace-secret", "\x1b"):
            self.assertNotIn(forbidden, reason)

    def test_valid_prefixes_indentation_and_eof_marker_get_no_hints(self):
        diff = VALID + "\\ No newline at end of file\n"
        old = patch_failure_reason(ValueError(), "git_check", "error: corrupt patch at line 6")
        self.assertEqual(self.reason(diff), old)

    def test_actual_empty_hunk_line_is_reported_but_final_separator_is_not(self):
        self.assertNotIn("Missing hunk line prefix", self.reason(VALID))
        reason = self.reason(VALID + "\n")
        self.assertIn("diff lines 7.", reason)
        self.assertNotIn("diff lines 8", reason)

    def test_multiple_hunks_and_header_like_source_lines(self):
        diff = ("--- a/factorial.py\n+++ b/factorial.py\n@@ -1 +1 @@\n"
                "--- source text\nbare line\n@@ -3 +3 @@ function\n"
                "+++ source text\nanother bare line\n")
        self.assertIn("diff lines 5, 8.", self.reason(diff))

    def test_wrong_header_targets_are_not_echoed(self):
        diff = VALID.replace("a/factorial.py", "a/private-project.py")
        self.assertNotIn("private-project", self.reason(diff))

    def test_unknown_hunk_format_does_not_attempt_to_parse_or_repair_it(self):
        diff = "--- a/factorial.py\n+++ b/factorial.py\n@@ malformed @@\nbare line\n"
        self.assertEqual(self.reason(diff), self.reason(""))

    def test_message_and_reported_line_list_are_bounded(self):
        reason = self.reason("@@ -1 +1 @@\n" + "private line\n" * 100)
        self.assertIn("additional lines omitted", reason)
        self.assertLessEqual(len(reason), 600)
        self.assertNotIn("private line", reason)

    def test_non_structural_failures_do_not_get_structure_hints(self):
        reason = self.reason("@@ -1 +1 @@\nbare line\n", stage="syntax_check")
        self.assertNotIn("Missing", reason)

    def test_valid_patch_still_uses_original_git_checks_and_explicit_approval(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "factorial.py"
            before = b"value = 1\nprint(value)\n"
            target.write_bytes(before)
            tools = WorkspaceTools(Workspace(temporary))
            tools.read_file("factorial.py")

            def approve(prompt):
                self.assertEqual(prompt, "Apply this patch? [y/N] ")
                self.assertEqual(target.read_bytes(), before)
                return "yes"

            with patch("builtins.input", side_effect=approve) as approval, patch("builtins.print"):
                with patch("harness.diagnostics._patch_structure_hints", side_effect=AssertionError("must not validate")):
                    with patch("harness.patch_editor.subprocess.run", wraps=subprocess.run) as git:
                        result = tools.apply_diff("factorial.py", VALID)
            self.assertEqual(result["status"], "success")
            self.assertEqual(target.read_bytes(), b"value = 2\nprint(value)\n")
            approval.assert_called_once()
            self.assertEqual(git.call_count, 2)
            for call in git.call_args_list:
                self.assertEqual(call.kwargs["input"], VALID)
                self.assertIn("--recount", call.args[0])
