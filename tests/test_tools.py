import difflib
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from harness.tools import TOOL_DEFINITIONS, WorkspaceTools
from harness.workspace import Workspace


BEFORE = b"value = 1\nprint(value)\n"
AFTER = b"value = 2\nprint(value)\n"


def make_diff(before=BEFORE, after=AFTER, path="factorial.py"):
    return "".join(difflib.unified_diff(
        before.decode().splitlines(keepends=True), after.decode().splitlines(keepends=True),
        fromfile=f"a/{path}", tofile=f"b/{path}"))


class TestWorkspaceTools(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.demo = self.root / "demo"
        self.demo.mkdir()
        self.target = self.demo / "factorial.py"
        self.target.write_bytes(BEFORE)
        self.outside = self.root / "outside.py"
        self.outside.write_bytes(b"# outside sentinel\n")
        self.tools = WorkspaceTools(Workspace(str(self.demo)))
        approval = patch("builtins.input", return_value="yes")
        self.approval = approval.start()
        self.addCleanup(approval.stop)
        output = patch("builtins.print")
        self.output = output.start()
        self.addCleanup(output.stop)

    def tearDown(self):
        self.assertEqual(self.outside.read_bytes(), b"# outside sentinel\n")
        self.assertEqual(list(self.demo.rglob(".icode-patch-*")), [])

    def read(self):
        return self.tools.read_file("factorial.py")

    def apply(self, diff=None):
        return self.tools.apply_diff("factorial.py", make_diff() if diff is None else diff)

    def test_native_definitions_with_strict_schemas(self):
        self.assertEqual([tool["function"]["name"] for tool in TOOL_DEFINITIONS],
                         ["read_file", "apply_diff", "run_tests", "list_files", "read_lines", "search_text", "search_semantic", "create_file"])
        for tool in TOOL_DEFINITIONS:
            self.assertEqual(tool["type"], "function")
            schema = tool["function"]["parameters"]
            self.assertFalse(schema["additionalProperties"])
            self.assertEqual(set(schema["required"]), set(schema["properties"]))

    def test_read_returns_exact_utf8_whitespace_line_endings_and_eof(self):
        for content in (b"", b"# no final newline", b"value = 1\n", b"value = 1\r",
                        "# שלום\r\nvalue = 1\r\n".encode()):
            with self.subTest(content=content):
                self.target.write_bytes(content)
                self.assertEqual(self.read(), {"status": "success", "path": "factorial.py",
                                              "content": content.decode(),
                                              "ends_with_newline": content.endswith(b"\n")})
                self.assertEqual(self.target.read_bytes(), content)
        self.approval.assert_not_called()

    def test_read_returns_captured_bytes_without_second_read(self):
        editor = Mock(original_content=BEFORE)
        with patch("harness.tools.FilePatch", return_value=editor) as constructor:
            with patch.object(self.tools.workspace, "read_file", side_effect=AssertionError("second read")):
                self.assertEqual(self.read()["content"], BEFORE.decode())
        constructor.assert_called_once_with(self.tools.workspace, "factorial.py", protect_tests=True)
        editor.apply.return_value = True
        self.assertEqual(self.apply()["status"], "success")
        editor.apply.assert_called_once_with(make_diff())  # No approval callback override.

    def test_dispatch_read_and_approved_patch_integration(self):
        self.assertEqual(self.tools.execute("read_file", {"path": "factorial.py"})["content"], BEFORE.decode())

        def approve(prompt):
            self.output.assert_any_call(f"Patch preview for factorial.py:\n{make_diff()}")
            self.assertEqual(self.target.read_bytes(), BEFORE)
            return "yes"

        self.approval.side_effect = approve
        result = self.tools.execute("apply_diff", {"path": "factorial.py", "diff": make_diff()})
        self.assertEqual(result, {"status": "success", "path": "factorial.py"})
        self.assertEqual(self.target.read_bytes(), AFTER)
        self.approval.assert_called_once_with("Apply this patch? [y/N] ")

    def test_apply_requires_prior_read_of_same_file(self):
        self.assertEqual(self.apply()["code"], "read_required")
        (self.demo / "other.py").write_bytes(BEFORE)
        self.tools.read_file("other.py")
        self.assertEqual(self.apply()["code"], "read_required")
        self.assertEqual(self.target.read_bytes(), BEFORE)
        self.approval.assert_not_called()

    def test_success_consumes_snapshot_and_reread_allows_next_edit(self):
        self.read()
        self.assertEqual(self.apply()["status"], "success")
        back = make_diff(AFTER, BEFORE)
        self.assertEqual(self.apply(back)["code"], "read_required")
        self.assertEqual(self.target.read_bytes(), AFTER)
        self.assertEqual(self.read()["content"], AFTER.decode())
        self.assertEqual(self.apply(back)["status"], "success")
        self.assertEqual(self.target.read_bytes(), BEFORE)
        self.assertEqual(self.approval.call_count, 2)

    def test_cancellation_preserves_file_and_requires_approval_on_retry(self):
        self.read()
        for answer in ("", "n", "maybe"):
            self.approval.return_value = answer
            self.assertEqual(self.apply()["status"], "cancelled")
            self.assertEqual(self.target.read_bytes(), BEFORE)
        self.approval.return_value = "y"
        self.assertEqual(self.apply()["status"], "success")
        self.assertEqual(self.approval.call_count, 4)

    def test_source_change_after_read_is_not_overwritten(self):
        self.read()
        changed = BEFORE + b"# manual change\n"
        self.target.write_bytes(changed)
        result = self.apply()
        self.assertEqual((result["code"], result["stage"]), ("source_changed", "source_check"))
        self.assertEqual(self.target.read_bytes(), changed)
        self.approval.assert_not_called()

    def test_change_during_approval_is_not_overwritten(self):
        self.read()
        changed = BEFORE + b"# concurrent edit\n"

        def approve(prompt):
            self.target.write_bytes(changed)
            return "y"

        self.approval.side_effect = approve
        result = self.apply()
        self.assertEqual((result["code"], result["stage"]), ("source_changed", "source_recheck"))
        self.assertEqual(self.target.read_bytes(), changed)

    def test_absolute_traversal_and_alias_paths_rejected_for_both_tools(self):
        self.read()
        paths = (str(self.target), str(self.outside), "../outside.py", "a/../../outside.py",
                 "./factorial.py", "a/../factorial.py", "a//file.py", "")
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.tools.read_file(path)["code"], "invalid_path")
                self.assertEqual(self.tools.apply_diff(path, make_diff())["code"], "invalid_path")
        self.assertEqual(self.target.read_bytes(), BEFORE)
        self.approval.assert_not_called()

    def test_forbidden_missing_and_directory_targets_cannot_be_read_or_edited(self):
        for path in (".env", ".hidden.py", ".git/config.py", "file.txt", "missing.py", "folder.py"):
            target = self.demo / path
            if path == "folder.py":
                target.mkdir()
            elif path != "missing.py":
                target.parent.mkdir(exist_ok=True)
                target.write_text("private sentinel")
            with self.subTest(path=path):
                self.assertEqual(self.tools.read_file(path)["code"], "invalid_path")
                self.assertEqual(self.tools.apply_diff(path, make_diff())["code"], "read_required")
        self.approval.assert_not_called()

    def test_symlinks_to_files_or_directories_inside_and_outside_rejected(self):
        (self.demo / "external.py").symlink_to(self.outside)
        (self.demo / "internal.py").symlink_to(self.target)
        (self.demo / "external_dir").symlink_to(self.root, target_is_directory=True)
        (self.demo / "internal_dir").symlink_to(self.demo, target_is_directory=True)
        for path in ("external.py", "internal.py", "external_dir/outside.py", "internal_dir/factorial.py"):
            with self.subTest(path=path):
                self.assertEqual(self.tools.read_file(path)["code"], "invalid_path")
                self.assertEqual(self.tools.apply_diff(path, make_diff())["code"], "read_required")

    def test_target_swapped_for_external_symlink_after_read_is_rejected(self):
        self.read()
        self.target.unlink()
        self.target.symlink_to(self.outside)
        self.assertEqual(self.apply()["status"], "error")
        self.assertTrue(self.target.is_symlink())
        self.approval.assert_not_called()

    def test_non_utf8_and_failed_reread_invalidate_old_snapshot(self):
        self.read()
        self.target.write_bytes(b"\xff")
        self.assertEqual(self.read()["code"], "read_failed")
        self.target.write_bytes(BEFORE)
        self.assertEqual(self.apply()["code"], "read_required")

    def test_read_os_error_has_defined_result_without_sensitive_exception(self):
        self.read()
        with patch("harness.tools.FilePatch", side_effect=PermissionError("private sentinel")):
            result = self.read()
        self.assertEqual(result["code"], "read_failed")
        self.assertNotIn("private sentinel", str(result))
        self.assertEqual(self.apply()["code"], "read_required")

    def test_invalid_arguments_and_approval_overrides_are_rejected_before_io(self):
        cases = [("read_file", None), ("read_file", "{}"), ("read_file", {}),
                 ("read_file", {"path": 1}), ("read_file", {"path": "factorial.py", "extra": "x"}),
                 ("apply_diff", {"path": "factorial.py"}),
                 ("apply_diff", {"path": "factorial.py", "diff": None}),
                 ("apply_diff", {"path": "factorial.py", "diff": make_diff(), "confirm": "yes"}),
                 ("apply_diff", {"path": "factorial.py", "diff": make_diff(), "auto_approve": "yes"})]
        with patch("harness.tools.FilePatch") as editor:
            for name, arguments in cases:
                with self.subTest(name=name, arguments=arguments):
                    self.assertEqual(self.tools.execute(name, arguments)["code"], "invalid_arguments")
            editor.assert_not_called()
        self.approval.assert_not_called()

    def test_direct_method_invalid_types_and_empty_diffs(self):
        for path in (None, 1, [], {}):
            self.assertEqual(self.tools.read_file(path)["code"], "invalid_path")
            self.assertEqual(self.tools.apply_diff(path, make_diff())["code"], "invalid_path")
        self.read()
        for diff in (None, 1, {}, [], "", " \n"):
            self.assertEqual(self.tools.apply_diff("factorial.py", diff)["code"], "invalid_arguments")
        self.approval.assert_not_called()

    def test_unknown_tools_do_not_dispatch(self):
        for name in ("delete_file", "search", None, [], {}):
            self.assertEqual(self.tools.execute(name, {})["code"], "unknown_tool")
        self.approval.assert_not_called()

    def test_malformed_wrong_context_or_invalid_python_patch_preserves_original(self):
        self.read()
        invalid = ("not a diff", make_diff().replace("@@ -1,2 +1,2 @@", "@@ broken @@"),
                   make_diff().replace(" print(value)", " print(other)"),
                   make_diff(after=b"value = (\nprint(value)\n"))
        for diff in invalid:
            with self.subTest(diff=diff):
                self.assertEqual(self.apply(diff)["code"], "patch_failed")
                self.assertEqual(self.target.read_bytes(), BEFORE)
        self.approval.assert_not_called()

    def test_other_targets_multiple_files_and_unsafe_control_characters_rejected(self):
        self.read()
        for diff in (make_diff(path="../outside.py"), make_diff(path="other.py"),
                     make_diff() + make_diff(path="other.py"), make_diff() + "\x1b[2J"):
            with self.subTest(diff=diff):
                self.assertEqual(self.apply(diff)["code"], "patch_failed")
                self.assertEqual(self.target.read_bytes(), BEFORE)
        self.approval.assert_not_called()

    def test_git_missing_or_timeout_produces_structured_error(self):
        self.read()
        for failure in (FileNotFoundError(), subprocess.TimeoutExpired(["git"], 5)):
            with self.subTest(failure=type(failure).__name__):
                with patch("harness.patch_editor.subprocess.run", side_effect=failure):
                    result = self.apply()
                self.assertEqual((result["code"], result["stage"]), ("patch_failed", "git_check"))
                self.assertEqual(self.target.read_bytes(), BEFORE)
        self.approval.assert_not_called()

    def test_replacement_failure_and_unavailable_input_preserve_original(self):
        self.read()
        with patch("harness.patch_editor.os.replace", side_effect=PermissionError("private sentinel")):
            result = self.apply()
        self.assertEqual(result["code"], "patch_failed")
        self.assertNotIn("private sentinel", str(result))
        self.assertEqual(self.target.read_bytes(), BEFORE)
        self.approval.side_effect = EOFError()
        self.assertEqual(self.apply()["code"], "patch_failed")
        self.assertEqual(self.target.read_bytes(), BEFORE)

    def test_nested_file_uses_snapshot_and_existing_patch_engine(self):
        target = self.demo / "src" / "factorial.py"
        target.parent.mkdir()
        target.write_bytes(BEFORE)
        self.assertEqual(self.tools.read_file("src/factorial.py")["status"], "success")
        result = self.tools.apply_diff("src/factorial.py", make_diff(path="src/factorial.py"))
        self.assertEqual(result["status"], "success")
        self.assertEqual(target.read_bytes(), AFTER)
        self.assertEqual(self.target.read_bytes(), BEFORE)


if __name__ == "__main__":
    unittest.main()
