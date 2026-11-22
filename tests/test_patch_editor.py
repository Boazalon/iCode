import ast
import difflib
from pathlib import Path
import stat
import subprocess
import tempfile
import traceback
import unittest
from unittest.mock import patch

from harness.patch_editor import FilePatch
from harness.workspace import Workspace


ORIGINAL = b"value = 1\nprint(value)\n"
UPDATED = b"value = 2\nprint(value)\n"


def make_diff(before=ORIGINAL, after=UPDATED, filename="factorial.py"):
    return "".join(difflib.unified_diff(
        before.decode().splitlines(keepends=True),
        after.decode().splitlines(keepends=True),
        fromfile=f"a/{filename}", tofile=f"b/{filename}",
    ))


class TestFilePatch(unittest.TestCase):

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.workspace = Workspace(str(self.root))
        self.target = self.root / "factorial.py"
        self.target.write_bytes(ORIGINAL)
        self.diff = make_diff()
        printer = patch("builtins.print")
        self.output = printer.start()
        self.addCleanup(printer.stop)
        approval = patch("builtins.input", return_value="y")
        self.approval = approval.start()
        self.addCleanup(approval.stop)

    def tearDown(self):
        self.assertEqual(list(self.root.rglob(".icode-patch-*")), [])

    def test_valid_patch_is_previewed_before_approval_and_preserves_permissions(self):
        self.target.chmod(0o754)
        editor = FilePatch(self.workspace, "factorial.py")

        def approve(prompt):
            self.output.assert_any_call(f"Patch preview for factorial.py:\n{self.diff}")
            self.assertEqual(self.target.read_bytes(), ORIGINAL)
            return "y"

        self.approval.side_effect = approve
        self.assertTrue(editor.apply(self.diff))
        self.assertEqual(self.target.read_bytes(), UPDATED)
        self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o754)
        self.approval.assert_called_once_with("Apply this patch? [y/N] ")

    def test_git_style_headers_are_supported(self):
        diff = "diff --git a/factorial.py b/factorial.py\n" + self.diff

        self.assertTrue(FilePatch(self.workspace, "factorial.py").apply(diff))
        self.assertEqual(self.target.read_bytes(), UPDATED)

    def test_syntax_check_parses_reconstructed_file_before_approval(self):
        with patch("harness.patch_editor.ast.parse", wraps=ast.parse) as parse:
            def approve(prompt):
                parse.assert_called_once_with(UPDATED)
                self.assertEqual(self.target.read_bytes(), ORIGINAL)
                return "yes"

            self.approval.side_effect = approve
            self.assertTrue(FilePatch(self.workspace, "factorial.py").apply(self.diff))

        self.assertEqual(self.target.read_bytes(), UPDATED)

    def test_invalid_python_preserves_source_and_does_not_expose_syntax_error_source(self):
        invalid = b"value = (sk-or-v1-fake-secret\nprint(value)\n"

        with self.assertRaisesRegex(ValueError, "invalid Python syntax") as caught:
            FilePatch(self.workspace, "factorial.py").apply(make_diff(after=invalid))

        self.assertEqual(self.target.read_bytes(), ORIGINAL)
        self.approval.assert_not_called()
        self.output.assert_not_called()
        displayed = "".join(traceback.format_exception(caught.exception))
        self.assertNotIn("sk-or-v1-fake-secret", displayed)
        self.assertNotIn("SyntaxError", displayed)

    def test_malformed_patch_leaves_original_unchanged(self):
        broken = self.diff.replace("@@ -1,2 +1,2 @@", "@@ malformed @@")

        with self.assertRaisesRegex(ValueError, "Patch cannot be applied"):
            FilePatch(self.workspace, "factorial.py").apply(broken)

        self.assertEqual(self.target.read_bytes(), ORIGINAL)
        self.approval.assert_not_called()

    def test_one_failing_hunk_rejects_the_whole_patch(self):
        before = "".join(f"value_{i} = {i}\n" for i in range(20)).encode()
        after = before.replace(b"value_1 = 1", b"value_1 = 100").replace(
            b"value_18 = 18", b"value_18 = 180"
        )
        self.target.write_bytes(before)
        broken = make_diff(before, after).replace("-value_18 = 18", "-value_18 = 999")

        with self.assertRaisesRegex(ValueError, "Patch cannot be applied"):
            FilePatch(self.workspace, "factorial.py").apply(broken)

        self.assertEqual(self.target.read_bytes(), before)
        self.approval.assert_not_called()

    def test_changed_file_is_rejected_even_if_patch_context_could_match(self):
        editor = FilePatch(self.workspace, "factorial.py")
        changed = ORIGINAL + b"# unrelated manual edit\n"
        self.target.write_bytes(changed)

        with self.assertRaisesRegex(ValueError, "File changed since it was read"):
            editor.apply(self.diff)

        self.assertEqual(self.target.read_bytes(), changed)
        self.approval.assert_not_called()

    def test_change_while_waiting_for_approval_is_preserved(self):
        editor = FilePatch(self.workspace, "factorial.py")
        changed = ORIGINAL + b"# edit during preview\n"

        def approve(prompt):
            self.target.write_bytes(changed)
            return "yes"

        self.approval.side_effect = approve
        with self.assertRaisesRegex(ValueError, "File changed since it was read"):
            editor.apply(self.diff)

        self.assertEqual(self.target.read_bytes(), changed)

    def test_cancellation_does_not_write_the_original(self):
        for answer in ("", "n", "maybe"):
            with self.subTest(answer=answer):
                self.approval.return_value = answer
                self.assertFalse(FilePatch(self.workspace, "factorial.py").apply(self.diff))
                self.assertEqual(self.target.read_bytes(), ORIGINAL)

    def test_other_targets_and_multiple_files_are_rejected(self):
        other = self.root / "other.py"
        other.write_bytes(ORIGINAL)
        invalid = (
            make_diff(filename="other.py"),
            self.diff.replace("--- a/factorial.py", "--- a/other.py"),
            self.diff.replace("+++ b/factorial.py", "+++ b/../outside.py"),
            self.diff + make_diff(filename="other.py"),
            self.diff.replace("--- a/factorial.py", "--- /dev/null"),
            self.diff.replace("+++ b/factorial.py", "+++ /dev/null"),
        )
        for diff in invalid:
            with self.subTest(diff=diff):
                with self.assertRaisesRegex(ValueError, "only the allowed file"):
                    FilePatch(self.workspace, "factorial.py").apply(diff)
                self.assertEqual(self.target.read_bytes(), ORIGINAL)
                self.assertEqual(other.read_bytes(), ORIGINAL)
        self.approval.assert_not_called()

    def test_outside_hidden_missing_and_non_python_targets_are_rejected(self):
        names = (
            "../outside.py", str(self.target), "./factorial.py", "a/../factorial.py",
            ".hidden.py", "missing.py", "file.txt",
        )
        for filename in names:
            with self.subTest(filename=filename):
                with self.assertRaises(ValueError):
                    FilePatch(self.workspace, filename)

    def test_symlinks_in_target_or_parent_are_rejected(self):
        link = self.root / "link.py"
        link.symlink_to(self.target)
        alias = self.root / "alias"
        alias.symlink_to(self.root, target_is_directory=True)

        for filename in ("link.py", "alias/factorial.py"):
            with self.subTest(filename=filename):
                with self.assertRaisesRegex(ValueError, "symlinks"):
                    FilePatch(self.workspace, filename)
        self.assertEqual(self.target.read_bytes(), ORIGINAL)

    def test_file_operations_and_unsafe_preview_characters_are_rejected(self):
        invalid = (
            "old mode 100644\nnew mode 100755\n" + self.diff,
            "rename from other.py\nrename to factorial.py\n" + self.diff,
            "GIT binary patch\n" + self.diff,
            self.diff + "\x1b[2J",
        )
        for diff in invalid:
            with self.subTest(diff=diff):
                with self.assertRaises(ValueError):
                    FilePatch(self.workspace, "factorial.py").apply(diff)
                self.assertEqual(self.target.read_bytes(), ORIGINAL)
        self.approval.assert_not_called()

    def test_nested_target_inside_git_repository_is_actually_updated(self):
        subprocess.run(["git", "init", "--quiet", str(self.root)], check=True, capture_output=True)
        nested = self.root / "src" / "factorial.py"
        nested.parent.mkdir()
        nested.write_bytes(ORIGINAL)

        self.assertTrue(FilePatch(self.workspace, "src/factorial.py").apply(
            make_diff(filename="src/factorial.py")
        ))
        self.assertEqual(nested.read_bytes(), UPDATED)
        self.assertEqual(self.target.read_bytes(), ORIGINAL)

    def test_missing_git_and_timeout_leave_original_unchanged(self):
        failures = (
            (FileNotFoundError(), "Git is not available"),
            (subprocess.TimeoutExpired(["git", "apply"], 5), "timed out"),
        )
        for failure, message in failures:
            with self.subTest(message=message):
                with patch("harness.patch_editor.subprocess.run", side_effect=failure):
                    with self.assertRaisesRegex(RuntimeError, message):
                        FilePatch(self.workspace, "factorial.py").apply(self.diff)
                self.assertEqual(self.target.read_bytes(), ORIGINAL)
        self.approval.assert_not_called()

    def test_failure_after_successful_check_does_not_write_original(self):
        responses = (
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 1, "", "patch application failed"),
        )
        with patch("harness.patch_editor.subprocess.run", side_effect=responses) as runner:
            with self.assertRaisesRegex(ValueError, "patch application failed"):
                FilePatch(self.workspace, "factorial.py").apply(self.diff)
        self.assertIn("--check", runner.call_args_list[0].args[0])
        self.assertNotIn("--check", runner.call_args_list[1].args[0])
        self.assertEqual(self.target.read_bytes(), ORIGINAL)
        self.approval.assert_not_called()

    def test_failed_replacement_leaves_original_unchanged(self):
        with patch("harness.patch_editor.os.replace", side_effect=PermissionError("Denied")):
            with self.assertRaisesRegex(RuntimeError, "Could not replace the file"):
                FilePatch(self.workspace, "factorial.py").apply(self.diff)
        self.assertEqual(self.target.read_bytes(), ORIGINAL)


if __name__ == "__main__":
    unittest.main()
