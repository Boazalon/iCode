"""Visible-test integrity and tools-only patch protection on authored fixtures."""

from dataclasses import FrozenInstanceError
import difflib
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from harness.patch_editor import FilePatch
from harness.test_integrity import TestBaseline, TestIntegrityError, TestWriteProtectedError
from harness.tools import WorkspaceTools
from harness.workspace import Workspace


BEFORE = b"value = 1\n"
AFTER = b"value = 2\n"


def diff(path):
    return "".join(difflib.unified_diff(
        BEFORE.decode().splitlines(keepends=True), AFTER.decode().splitlines(keepends=True),
        fromfile="a/" + path, tofile="b/" + path,
    ))


class TestVisibleTestProtection(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.workspace = Workspace(str(self.root))
        self.tests = self.root / "tests"
        self.tests.mkdir()
        (self.tests / "fixtures").mkdir()
        (self.tests / "__init__.py").write_bytes(b"")
        (self.tests / "helpers.py").write_bytes(BEFORE)
        (self.tests / "fixtures/input.bin").write_bytes(b"\x00\xff\x01")
        self.target = self.tests / "test_case.py"
        self.target.write_bytes(BEFORE)
        (self.root / "demo.py").write_bytes(BEFORE)

    def assert_changed(self, action):
        baseline = TestBaseline.capture(self.workspace)
        saved = baseline.entries, baseline.digest
        action()
        with self.assertRaisesRegex(TestIntegrityError, "^tests_changed$"):
            baseline.verify(self.root)
        self.assertEqual((baseline.entries, baseline.digest), saved)

    def test_fixed_baseline_covers_names_helpers_fixtures_and_exact_bytes(self):
        baseline = TestBaseline.capture(self.workspace)
        self.assertEqual([name for name, _ in baseline.entries], [
            "tests/__init__.py", "tests/fixtures/input.bin", "tests/helpers.py", "tests/test_case.py",
        ])
        self.assertEqual(len(baseline.digest), 64)
        baseline.verify(self.root)
        self.assertEqual(baseline, TestBaseline.capture(self.workspace))
        with self.assertRaises(FrozenInstanceError):
            baseline.entries = ()

    def test_same_length_content_change_is_detected(self):
        self.assert_changed(lambda: self.target.write_bytes(AFTER))

    def test_added_file_is_detected(self):
        self.assert_changed(lambda: (self.tests / "new_helper.py").write_bytes(BEFORE))

    def test_deleted_file_is_detected(self):
        self.assert_changed(self.target.unlink)

    def test_renamed_file_with_identical_content_is_detected(self):
        self.assert_changed(lambda: self.target.rename(self.tests / "test_renamed.py"))

    def test_renamed_fixture_directory_is_detected(self):
        self.assert_changed(lambda: (self.tests / "fixtures").rename(self.tests / "data"))

    def test_non_python_fixture_change_is_detected(self):
        self.assert_changed(lambda: (self.tests / "fixtures/input.bin").write_bytes(b"\x00\xff\x02"))

    def test_source_changes_and_test_timestamps_do_not_change_the_baseline(self):
        baseline = TestBaseline.capture(self.workspace)
        (self.root / "demo.py").write_bytes(AFTER)
        self.target.touch()
        baseline.verify(self.root)

    def test_identical_copy_matches_and_corrupt_copy_does_not(self):
        baseline = TestBaseline.capture(self.workspace)
        with tempfile.TemporaryDirectory() as temporary:
            copied = Path(temporary)
            shutil.copytree(self.tests, copied / "tests")
            baseline.verify(copied)
            (copied / "tests/helpers.py").write_bytes(AFTER)
            with self.assertRaisesRegex(TestIntegrityError, "tests_changed"):
                baseline.verify(copied)
        baseline.verify(self.root)

    def test_generated_caches_are_excluded_from_the_contract(self):
        baseline = TestBaseline.capture(self.workspace)
        (self.tests / "__pycache__").mkdir()
        (self.tests / "__pycache__/helper.pyc").write_bytes(b"cache")
        (self.tests / "other.pyc").write_bytes(b"cache")
        baseline.verify(self.root)

    def test_cache_like_names_do_not_hide_non_cache_files(self):
        package = self.tests / "package.pyc"
        package.mkdir()
        nested = package / "helper.py"
        nested.write_bytes(BEFORE)
        self.assert_changed(lambda: nested.write_bytes(AFTER))

    def test_regular_file_named_pycache_is_part_of_the_contract(self):
        self.assert_changed(lambda: (self.tests / "__pycache__").write_bytes(BEFORE))

    def test_hidden_file_addition_is_rejected_without_reading_it(self):
        self.assert_changed(lambda: (self.tests / ".hidden.py").write_bytes(BEFORE))

    def test_symlink_to_file_or_directory_is_rejected(self):
        for name, target in (("alias.py", self.root / "demo.py"), ("alias", self.root)):
            with self.subTest(name=name):
                link = self.tests / name
                link.symlink_to(target)
                with self.assertRaisesRegex(TestIntegrityError, "unsafe_tests"):
                    TestBaseline.capture(self.workspace)
                link.unlink()

    def test_symlinked_tests_root_is_rejected(self):
        self.tests.rename(self.root / "original_tests")
        self.tests.symlink_to(self.root / "original_tests")
        with self.assertRaisesRegex(TestIntegrityError, "unsafe_tests"):
            TestBaseline.capture(self.workspace)

    def test_missing_tests_tree_cannot_reset_a_baseline(self):
        self.assert_changed(lambda: self.tests.rename(self.root / "removed_tests"))
        with self.assertRaisesRegex(TestIntegrityError, "missing_tests_directory"):
            TestBaseline.capture(self.workspace)

    def test_non_regular_file_is_rejected_without_blocking(self):
        os.mkfifo(self.tests / "pipe.py")
        with self.assertRaisesRegex(TestIntegrityError, "unsafe_tests"):
            TestBaseline.capture(self.workspace)

    def test_manifest_size_and_file_count_are_bounded(self):
        for name, value in (("MAX_TEST_BYTES", 1), ("MAX_TEST_FILES", 1)):
            with self.subTest(name=name), patch("harness.test_integrity." + name, value):
                with self.assertRaisesRegex(TestIntegrityError, "test_manifest_limit"):
                    TestBaseline.capture(self.workspace)

    def test_tools_can_read_tests_but_patch_is_blocked_inside_filepatch(self):
        tools = WorkspaceTools(self.workspace)
        baseline = TestBaseline.capture(self.workspace)
        read = tools.read_file("tests/test_case.py")
        self.assertEqual((read["status"], read["content"]), ("success", BEFORE.decode()))
        with patch("builtins.input") as approve, patch.object(FilePatch, "_git_apply") as git:
            result = tools.apply_diff("tests/test_case.py", diff("tests/test_case.py"))
        self.assertEqual((result["status"], result["code"], result["stage"]), ("error", "tests_protected", "write_protection"))
        approve.assert_not_called()
        git.assert_not_called()
        baseline.verify(self.root)

    def test_direct_protected_filepatch_allows_capture_but_not_application(self):
        editor = FilePatch(self.workspace, "tests/test_case.py", protect_tests=True)
        self.assertEqual(editor.original_content, BEFORE)
        with self.assertRaisesRegex(TestWriteProtectedError, "read-only"):
            editor.apply(diff("tests/test_case.py"), confirm=lambda prompt: True)
        self.assertEqual(self.target.read_bytes(), BEFORE)

    def test_case_variants_of_reserved_directory_cannot_be_edited(self):
        variant = self.root / "TeStS"
        variant.mkdir(exist_ok=True)
        (variant / "test_case.py").write_bytes(BEFORE)
        editor = FilePatch(self.workspace, "TeStS/test_case.py", protect_tests=True)
        with self.assertRaises(TestWriteProtectedError):
            editor.apply(diff("TeStS/test_case.py"))
        self.assertEqual((variant / "test_case.py").read_bytes(), BEFORE)

    def test_tools_cannot_disable_protection_through_arguments(self):
        tools = WorkspaceTools(self.workspace)
        result = tools.execute("apply_diff", {"path": "tests/test_case.py", "diff": diff("tests/test_case.py"), "protect_tests": False})
        self.assertEqual(result["code"], "invalid_arguments")

    def test_existing_path_checks_still_reject_aliases_and_symlinks(self):
        tools = WorkspaceTools(self.workspace)
        for name in ("./tests/test_case.py", "tests/../demo.py", str(self.target)):
            self.assertEqual(tools.read_file(name)["code"], "invalid_path")
        (self.root / "alias.py").symlink_to(self.target)
        self.assertEqual(tools.read_file("alias.py")["code"], "invalid_path")

    def test_source_edit_still_requires_approval_and_preserves_tests(self):
        baseline = TestBaseline.capture(self.workspace)
        tools = WorkspaceTools(self.workspace)
        tools.read_file("demo.py")
        with patch("builtins.input", return_value="yes") as approve, patch("builtins.print"):
            self.assertEqual(tools.apply_diff("demo.py", diff("demo.py"))["status"], "success")
        approve.assert_called_once()
        self.assertEqual((self.root / "demo.py").read_bytes(), AFTER)
        baseline.verify(self.root)

    def test_legacy_filepatch_default_keeps_previous_editing_behavior(self):
        editor = FilePatch(self.workspace, "tests/test_case.py")
        with patch("builtins.input", return_value="yes"), patch("builtins.print"):
            self.assertTrue(editor.apply(diff("tests/test_case.py")))
        self.assertEqual(self.target.read_bytes(), AFTER)


if __name__ == "__main__":
    unittest.main()
