"""Source-aware recovery, including immutable M2/M3/M5 patch evidence."""

import difflib
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from harness.patch_recovery import MAX_CONTEXT_JSON_BYTES, MAX_CONTEXT_LINES, MAX_RECOVERY_JSON_BYTES
from harness.tools import WorkspaceTools
from harness.workspace import Workspace


REPO = Path(__file__).resolve().parents[1]
M3 = REPO / "docs/experiments/milestone3/run-pNeIRP"
M5 = REPO / "docs/experiments/milestone5/combinations-2026-11-29-85wxjhl_"


def difference(before, after, path="factorial.py"):
    pieces = difflib.unified_diff(before.decode().splitlines(keepends=True), after.decode().splitlines(keepends=True),
                                  fromfile="a/" + path, tofile="b/" + path)
    return "".join(piece if piece.endswith("\n") else piece + "\n\\ No newline at end of file\n" for piece in pieces)


class TestPatchRecovery(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.target = self.root / "factorial.py"
        self.target.write_bytes(b"value = 1\nprint(value)\n")
        self.tools = WorkspaceTools(Workspace(str(self.root)))
        approval = patch("builtins.input", return_value="yes")
        self.approval = approval.start()
        self.addCleanup(approval.stop)
        output = patch("builtins.print")
        output.start()
        self.addCleanup(output.stop)

    def reject(self, content, wrong=None):
        self.target.write_bytes(content)
        self.tools.read_file("factorial.py")
        broken = difference(content.replace(b"value", b"other"), content.replace(b"value", b"updated"))
        return self.tools.apply_diff("factorial.py", broken if wrong is None else wrong)

    def assert_exact_context(self, result, content):
        recovery = result["recovery"]
        self.assertFalse(recovery["applied"])
        self.assertEqual(recovery["source_version"], "sha256:" + hashlib.sha256(content).hexdigest())
        self.assertEqual(recovery["source_state"], "matches_snapshot_at_check")
        self.assertFalse(recovery["requires_read_file"])
        context = recovery["source_context"]
        lines = content.split(b"\n")
        lines = [part + b"\n" for part in lines[:-1]] + ([lines[-1]] if lines[-1] else [])
        expected = b"".join(lines[context["start_line"] - 1:context["end_line"]])
        self.assertEqual(context["text"].encode(), expected)
        self.assertLessEqual(context["end_line"] - context["start_line"] + 1, MAX_CONTEXT_LINES)
        self.assertLessEqual(len(json.dumps(context).encode()), MAX_CONTEXT_JSON_BYTES)
        self.assertLessEqual(len(json.dumps(recovery).encode()), MAX_RECOVERY_JSON_BYTES)
        self.assertEqual(self.target.read_bytes(), content)

    def test_context_preserves_whitespace_tabs_crlf_unicode_and_unterminated_eof(self):
        content = '# שלום\r\nvalue = 1\r\n    \r\n\t# keep tab\r\nprint(value)'.encode()
        self.target.write_bytes(content)
        self.tools.read_file("factorial.py")
        editor = self.tools._snapshots["factorial.py"]
        with patch.object(editor, "apply", side_effect=ValueError("context failure")):
            editor.stage = "git_check"
            editor.git_stderr = "error: patch failed: factorial.py:2\n"
            result = self.tools.apply_diff("factorial.py", "unused")
        self.assertEqual(result["stage"], "git_check")
        self.assert_exact_context(result, content)
        self.assertFalse(result["recovery"]["source_eof"]["ends_with_lf"])
        self.assertFalse(result["recovery"]["source_eof"]["ends_with_crlf"])
        self.assertEqual(result["recovery"]["source_eof"]["line_count"], 5)
        self.approval.assert_not_called()

    def test_precise_eof_metadata_for_empty_lf_crlf_and_no_final_lf(self):
        for content, count, lf, crlf in ((b"", 0, False, False), (b"\n", 1, True, False),
                                       (b"x = 1\r\n", 1, True, True), (b"x = 1\r", 1, False, False)):
            result = self.reject(content, "not a diff")
            self.assertEqual(result["recovery"]["source_eof"], {
                "ends_with_lf": lf, "ends_with_crlf": crlf, "line_count": count, "byte_length": len(content)})
            self.assertNotIn("source_context", result["recovery"])

    def test_changed_source_invalidates_snapshot_even_if_later_restored(self):
        before = self.target.read_bytes()
        self.tools.read_file("factorial.py")
        self.target.write_bytes(before + b"# external\n")
        result = self.tools.apply_diff("factorial.py", difference(before, before.replace(b"1", b"2")))
        self.assertEqual(result["code"], "source_changed")
        self.assertTrue(result["recovery"]["requires_read_file"])
        self.assertNotIn("source_eof", result["recovery"])
        self.assertNotIn("source_context", result["recovery"])
        self.target.write_bytes(before)
        self.assertEqual(self.tools.apply_diff("factorial.py", "unused")["code"], "read_required")

    def test_changed_source_is_detected_even_when_headers_failed_first(self):
        self.tools.read_file("factorial.py")
        self.target.write_bytes(b"value = 99\n")
        result = self.tools.apply_diff("factorial.py", "not a diff")
        self.assertEqual(result["code"], "source_changed")
        self.assertNotIn("source_context", result["recovery"])
        self.assertNotIn("source_eof", result["recovery"])
        self.assertEqual(self.tools.apply_diff("factorial.py", "not a diff")["code"], "read_required")

    def test_unavailable_or_symlink_target_does_not_expose_old_source(self):
        self.target.write_bytes(b"# old private marker\n")
        self.tools.read_file("factorial.py")
        self.target.unlink()
        result = self.tools.apply_diff("factorial.py", "not a diff")
        self.assertEqual(result["code"], "read_required")
        self.assertNotIn("old private marker", json.dumps(result))
        self.assertEqual(result["recovery"]["source_state"], "unavailable")

    def test_source_changed_after_git_failure_never_labels_old_excerpt_current(self):
        self.tools.read_file("factorial.py")
        editor = self.tools._snapshots["factorial.py"]
        def fail_and_change(_diff):
            editor.stage = "git_check"
            editor.git_stderr = "error: patch failed: factorial.py:1\n"
            self.target.write_bytes(b"# changed\n")
            raise ValueError("context failure")
        with patch.object(editor, "apply", side_effect=fail_and_change):
            result = self.tools.apply_diff("factorial.py", "not used")
        self.assertTrue(result["recovery"]["requires_read_file"])
        self.assertNotIn("source_context", result["recovery"])

    def test_second_freshness_check_catches_change_while_context_is_built(self):
        self.tools.read_file("factorial.py")
        editor = self.tools._snapshots["factorial.py"]
        real = editor._check_current
        checks = 0
        def verify():
            nonlocal checks
            checks += 1
            if checks == 2:
                self.target.write_bytes(b"# external change\n")
            return real()
        # Header rejection makes the two checks belong to recovery itself.
        with patch.object(editor, "_check_current", side_effect=verify):
            result = self.tools.apply_diff("factorial.py", "bad")
        self.assertTrue(result["recovery"]["requires_read_file"])
        self.assertNotIn("source_eof", result["recovery"])

    def test_long_unicode_context_uses_whole_lines_and_stays_bounded(self):
        content = (("value = 1 # שלום" * 18 + "\n") * 30).encode()
        result = self.reject(content)
        self.assert_exact_context(result, content)
        self.assertLess(len(result["recovery"]["source_context"]["text"]), len(content.decode()))

    def test_oversized_line_is_omitted_instead_of_clipped(self):
        result = self.reject(b"value = 1 # " + b"x" * 10000)
        self.assertEqual(result["recovery"]["context_omitted"], "line_exceeds_limit")
        self.assertNotIn("source_context", result["recovery"])

    def test_sensitive_context_is_omitted_instead_of_redacted_as_exact(self):
        with patch.dict("os.environ", {"OPENROUTER_API_KEY": "recovery-fake-secret"}):
            result = self.reject(b"value = 1 # recovery-fake-secret\n")
        self.assertEqual(result["recovery"]["context_omitted"], "sensitive_content")
        self.assertNotIn("recovery-fake-secret", json.dumps(result))

    def test_git_reported_position_beyond_eof_selects_real_final_lines(self):
        content = b"value = 1\nprint(value)"
        self.target.write_bytes(content)
        self.tools.read_file("factorial.py")
        editor = self.tools._snapshots["factorial.py"]
        with patch.object(editor, "apply", side_effect=ValueError("bad context")):
            editor.stage = "git_check"
            editor.git_stderr = "error: patch failed: factorial.py:20\n"
            result = self.tools.apply_diff("factorial.py", "unused")
        self.assert_exact_context(result, content)
        self.assertEqual(result["recovery"]["source_context"]["git_reported_hunk_line"], 20)
        self.assertTrue(result["recovery"]["source_context"]["includes_eof"])
        self.assertFalse(result["recovery"]["source_context"]["text"].endswith("\n"))

    def test_other_target_in_diagnostic_cannot_select_or_echo_context(self):
        self.tools.read_file("factorial.py")
        editor = self.tools._snapshots["factorial.py"]
        with patch.object(editor, "apply", side_effect=ValueError("bad context")):
            editor.stage = "git_check"
            editor.git_stderr = "error: patch failed: /private/other.py:1\n"
            result = self.tools.apply_diff("factorial.py", "unused")
        self.assertNotIn("source_context", result["recovery"])
        self.assertNotIn("/private/other.py", json.dumps(result))

    def test_historical_qwen_context_failures_get_exact_real_source(self):
        content = (M3 / "baseline.txt").read_bytes()
        for filename in ("patch-001-lpp7aujp", "patch-002-eau1_5cv"):
            with self.subTest(filename=filename):
                folder = M3 / "patch-capture-r0vm5unb" / filename
                meta = json.loads((folder / "diagnostics.json").read_text())
                raw = (folder / meta["response_file"]).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), meta["original_sha256"])
                result = self.reject(content, raw.decode())
                self.assertEqual(result["code"], "patch_failed")
                self.assert_exact_context(result, content)
                self.assertIn("proposal, not file contents", result["recovery"]["instruction"])
        self.approval.assert_not_called()

    def test_historical_rejected_proposal_is_not_used_as_source(self):
        raw = (M3 / "patch-capture-bay2eody/patch-003-xlex_ujz/model-response.redacted.txt").read_text()
        content = (M3 / "baseline.txt").read_bytes()
        self.assertIn('-    if argv[0] == "route-count":', raw)
        self.assertNotIn(b"route-count", content)
        result = self.reject(content, raw)
        self.assertFalse(result["recovery"]["applied"])
        self.assertEqual(result["recovery"]["source_version"], "sha256:" + hashlib.sha256(content).hexdigest())
        self.assertNotIn("source_context", result["recovery"])  # Corrupt hunk, not a recognized context diagnostic.
        self.assertEqual(self.target.read_bytes(), content)

    def test_saved_m2_count_only_failure_still_applies_with_recount(self):
        folder = REPO / "docs/experiments/milestone2/local-recount-0_szmt7_"
        content = (folder / "baseline.txt").read_bytes()
        self.target.write_bytes(content)
        self.tools.read_file("factorial.py")
        result = self.tools.apply_diff("factorial.py", (folder / "original-response.diff").read_text())
        self.assertEqual(result["status"], "success")
        self.assertNotIn("recovery", result)
        self.approval.assert_called_once()

    def test_m5_valid_patch_with_missing_eof_markers_is_rejected_without_repair(self):
        content = (M5 / "baseline/calculator.py").read_bytes()
        target = self.root / "calculator.py"
        target.write_bytes(content)
        self.tools.read_file("calculator.py")
        valid = (M5 / "patch-root-cause-2026-11-29-hcg9ipqp/manual-valid-calculator.py.diff").read_text()
        result = self.tools.apply_diff("calculator.py", valid.replace("\\ No newline at end of file\n", ""))
        self.assertEqual(result["stage"], "git_check")
        excerpt = result["recovery"]["source_context"]
        self.assertTrue(excerpt["includes_eof"])
        self.assertFalse(excerpt["text"].endswith("\n"))
        self.assertEqual(target.read_bytes(), content)
        self.approval.assert_not_called()

    def test_corrected_diff_can_reuse_current_snapshot_but_still_needs_approval(self):
        before = b"value = 1\nprint(value)\n"
        rejected = self.reject(before)
        self.assertFalse(rejected["recovery"]["requires_read_file"])
        valid = difference(before, before.replace(b"1", b"2"))
        self.approval.return_value = "n"
        self.assertEqual(self.tools.apply_diff("factorial.py", valid)["status"], "cancelled")
        self.assertEqual(self.target.read_bytes(), before)
        self.approval.return_value = "yes"
        self.assertEqual(self.tools.apply_diff("factorial.py", valid)["status"], "success")
        self.assertEqual(self.approval.call_count, 2)

    def test_real_failed_qwen_patch_then_real_successful_patch_preserves_baseline_state(self):
        failed = (M3 / "patch-capture-r0vm5unb/patch-001-lpp7aujp/model-response.redacted.txt").read_text()
        content = (M3 / "baseline.txt").read_bytes()
        result = self.reject(content, failed)
        self.assert_exact_context(result, content)
        accepted = (M3 / "patch-capture-kw29t697/patch-001-7x90hufg/model-response.redacted.txt").read_text()
        self.assertEqual(self.tools.apply_diff("factorial.py", accepted)["status"], "success")
        expected = (M3 / "closure-zkl7wkmr/verified-candidate.factorial.txt").read_bytes()
        self.assertEqual(self.target.read_bytes(), expected)
        self.approval.assert_called_once()

    def test_post_publication_error_never_claims_no_change_was_applied(self):
        for stage in ("replace", "complete"):
            with self.subTest(stage=stage):
                self.target.write_bytes(b"value = 1\n")
                self.tools.read_file("factorial.py")
                editor = self.tools._snapshots["factorial.py"]
                def published_then_failed(_diff):
                    self.target.write_bytes(b"value = 2\n")
                    editor.stage = stage
                    raise OSError("cleanup or output failed after publication")
                with patch.object(editor, "apply", side_effect=published_then_failed):
                    result = self.tools.apply_diff("factorial.py", "unused")
                self.assertNotIn("recovery", result)
                self.assertEqual(self.target.read_bytes(), b"value = 2\n")


if __name__ == "__main__":
    unittest.main()
