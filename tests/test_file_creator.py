"""Exclusive creation fixtures are never imported or run on the host."""

from contextlib import contextmanager, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from harness.file_creator import MAX_FILE_BYTES
from harness.test_integrity import TestBaseline
from harness.tools import TOOL_DEFINITIONS, WorkspaceTools
from harness.workspace import Workspace


class TestFileCreator(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.parent = Path(temporary.name).resolve()
        self.root = self.parent / "demo"
        self.root.mkdir()
        (self.root / "tests").mkdir()
        self.test_file = self.root / "tests/test_visible.py"
        self.test_file.write_bytes(b"# protected test\n")
        self.workspace = Workspace(str(self.root))
        self.tools = WorkspaceTools(self.workspace, test_baseline=TestBaseline.capture(self.workspace))
        self.output = io.StringIO()
        stdout = redirect_stdout(self.output)
        stdout.__enter__()
        self.addCleanup(stdout.__exit__, None, None, None)
        approval = patch("builtins.input", return_value="yes")
        self.approval = approval.start()
        self.addCleanup(approval.stop)
        env = patch.dict("os.environ", {"OPENROUTER_API_KEY": "router-fake-key",
                                        "RESPAN_API_KEY": "respan-fake-key"}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def create(self, path="new.py", content="value = 1\n"):
        return self.tools.execute("create_file", {"path": path, "content": content})

    def test_native_schema_has_only_path_and_content(self):
        schema = next(tool["function"]["parameters"] for tool in TOOL_DEFINITIONS
                      if tool["function"]["name"] == "create_file")
        self.assertEqual(set(schema["properties"]), {"path", "content"})
        self.assertEqual(set(schema["required"]), {"path", "content"})
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(schema["properties"]["content"]["maxLength"], MAX_FILE_BYTES)

    def test_approved_creation_preserves_exact_utf8_bytes_and_restricts_permissions(self):
        for index, content in enumerate(("", "value = 1", "# שלום\r\nvalue = 1\r\n", "raise RuntimeError('not executed')\n")):
            path = f"new{index}.py"
            result = self.create(path, content)
            self.assertEqual(result, {"status": "success", "path": path})
            self.assertEqual((self.root / path).read_bytes(), content.encode("utf-8"))
            self.assertEqual((self.root / path).stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.approval.call_count, 4)

    def test_preview_precedes_creation_and_does_not_redact_written_bytes(self):
        content = '# router-fake-key respan-fake-key\nvalue = 1\n'
        def approve(prompt):
            self.assertEqual(prompt, "Create this file? [y/N] ")
            self.assertFalse((self.root / "new.py").exists())
            preview = self.output.getvalue()
            self.assertIn("New file preview for new.py:", preview)
            self.assertIn("[REDACTED]", preview)
            self.assertNotIn("router-fake-key", preview)
            self.assertNotIn("respan-fake-key", preview)
            return " YES "
        self.approval.side_effect = approve
        self.assertEqual(self.create(content=content)["status"], "success")
        self.assertEqual((self.root / "new.py").read_bytes(), content.encode())

    def test_existing_parent_supported_without_implicit_directory_creation(self):
        (self.root / "src").mkdir()
        self.assertEqual(self.create("src/__init__.py", "")["status"], "success")
        self.assertEqual(self.create("missing/new.py")["code"], "create_failed")
        self.assertFalse((self.root / "missing").exists())
        self.assertEqual(self.approval.call_count, 1)

    def test_existing_file_directory_symlink_fifo_and_hardlink_are_never_overwritten(self):
        original = self.root / "existing.py"
        original.write_bytes(b"# unchanged\n")
        (self.root / "folder.py").mkdir()
        (self.root / "link.py").symlink_to(original)
        (self.root / "dangling.py").symlink_to(self.parent / "missing.py")
        os.mkfifo(self.root / "pipe.py")
        os.link(original, self.root / "hard.py")
        for path in ("existing.py", "folder.py", "link.py", "dangling.py", "pipe.py", "hard.py"):
            self.assertEqual(self.create(path)["code"], "file_exists")
        self.assertEqual(original.read_bytes(), b"# unchanged\n")
        self.assertTrue((self.root / "link.py").is_symlink())
        self.assertTrue((self.root / "dangling.py").is_symlink())
        self.approval.assert_not_called()

    def test_paths_are_workspace_bound_and_share_discovery_exclusions(self):
        for path in ("", ".", "../outside.py", "a/../new.py", "./new.py", "a//new.py",
                     str(self.parent / "outside.py"), ".hidden.py", ".git/new.py", ".env",
                     "secret.py", "credentials.py", "node_modules/new.py", "build/new.py",
                     "new.json", "new.PY", "bad name.py", "bad\x1b.py", "bad\0.py", "C:/new.py"):
            with self.subTest(path=path):
                result = self.create(path)
                self.assertEqual(result["code"], "invalid_path")
                self.assertNotIn(str(self.parent), json.dumps(result))
        self.assertFalse((self.parent / "outside.py").exists())
        self.approval.assert_not_called()

    def test_tests_and_case_variants_are_write_protected(self):
        for path in ("tests/new.py", "Tests/new.py", "TESTS/new.py", "tests/test_visible.py"):
            self.assertEqual(self.create(path)["code"], "tests_protected")
        self.assertEqual(self.test_file.read_bytes(), b"# protected test\n")
        self.approval.assert_not_called()

    def test_symlink_parent_inside_and_outside_workspace_is_rejected(self):
        (self.root / "src").mkdir()
        (self.root / "inside").symlink_to(self.root / "src", target_is_directory=True)
        (self.root / "outside").symlink_to(self.parent, target_is_directory=True)
        for path in ("inside/new.py", "outside/new.py"):
            self.assertEqual(self.create(path)["status"], "error")
        self.assertFalse((self.parent / "new.py").exists())
        self.assertFalse((self.root / "src/new.py").exists())
        self.approval.assert_not_called()

    def test_invalid_arguments_cannot_supply_workspace_or_approval_override(self):
        cases = (None, [], "{}", {}, {"path": "new.py"}, {"content": ""},
                 {"path": None, "content": ""}, {"path": "new.py", "content": False},
                 {"path": "new.py", "content": "", "workspace": str(self.parent)},
                 {"path": "new.py", "content": "", "auto_approve": True},
                 {"path": "new.py", "content": "", "confirm": "yes"})
        with patch.object(self.workspace, "open_directory", side_effect=AssertionError("Unexpected I/O")):
            for arguments in cases:
                self.assertEqual(self.tools.execute("create_file", arguments)["code"], "invalid_arguments")
        self.assertEqual(self.tools.create_file(None, "")["code"], "invalid_arguments")
        self.assertEqual(self.tools.create_file("new.py", None)["code"], "invalid_arguments")
        self.approval.assert_not_called()

    def test_syntax_controls_encoding_and_byte_limits_reject_before_preview(self):
        for content, code in (("value = (", "invalid_python"), ('# private syntax sentinel\nif :', "invalid_python"),
                              ("# \x1b[2J", "invalid_arguments"), ("# \0", "invalid_arguments"),
                              ("# \ud800", "invalid_arguments"), ("#" * (MAX_FILE_BYTES + 1), "content_limit"),
                              ("#" + "שלום" * 40000, "content_limit")):
            with self.subTest(code=code):
                result = self.create(content=content)
                self.assertEqual(result["code"], code)
                self.assertNotIn("private syntax sentinel", json.dumps(result))
        self.approval.assert_not_called()
        self.assertFalse((self.root / "new.py").exists())
        self.assertEqual(self.output.getvalue(), "")
        self.assertEqual(self.create(content="#" * MAX_FILE_BYTES)["status"], "success")

    def test_cancellation_eof_and_interrupt_publish_nothing(self):
        for answer in ("", "n", "maybe"):
            self.approval.return_value = answer
            self.assertEqual(self.create()["status"], "cancelled")
            self.assertFalse((self.root / "new.py").exists())
        self.approval.side_effect = EOFError()
        self.assertEqual(self.create()["code"], "approval_unavailable")
        self.approval.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.create()
        self.assertFalse((self.root / "new.py").exists())

    def test_file_created_during_approval_is_preserved(self):
        def approve(prompt):
            (self.root / "new.py").write_bytes(b"# concurrent owner\n")
            return "yes"
        self.approval.side_effect = approve
        self.assertEqual(self.create()["code"], "file_exists")
        self.assertEqual((self.root / "new.py").read_bytes(), b"# concurrent owner\n")

    def test_exclusive_open_closes_the_check_to_write_race(self):
        original_open = os.open
        def race(path, flags, *args, **kwargs):
            if flags & os.O_CREAT:
                self.assertTrue(flags & os.O_EXCL)
                (self.root / "new.py").symlink_to(self.parent / "outside.py")
            return original_open(path, flags, *args, **kwargs)
        with patch("harness.file_creator.os.open", side_effect=race):
            self.assertEqual(self.create()["code"], "file_exists")
        self.assertTrue((self.root / "new.py").is_symlink())
        self.assertFalse((self.parent / "outside.py").exists())

    def test_parent_symlink_swapped_during_approval_cannot_escape(self):
        (self.root / "src").mkdir()
        def approve(prompt):
            (self.root / "src").rename(self.root / "old_src")
            (self.root / "src").symlink_to(self.parent, target_is_directory=True)
            return "yes"
        self.approval.side_effect = approve
        self.assertEqual(self.create("src/new.py")["status"], "error")
        self.assertFalse((self.parent / "new.py").exists())
        self.assertFalse((self.root / "old_src/new.py").exists())

    def test_test_baseline_is_rechecked_after_manual_approval(self):
        def approve(prompt):
            self.test_file.write_text("# external modification\n")
            return "yes"
        self.approval.side_effect = approve
        self.assertEqual(self.create()["code"], "tests_changed")
        self.assertFalse((self.root / "new.py").exists())

    def test_success_does_not_leave_an_old_read_snapshot_active(self):
        (self.root / "new.py").write_bytes(b"value = 1\n")
        self.tools.read_file("new.py")
        (self.root / "new.py").unlink()
        self.assertEqual(self.create()["status"], "success")
        self.assertEqual(self.tools.apply_diff("new.py", "unused")["code"], "read_required")

    @contextmanager
    def failing_writer(self, descriptor, mode, *, replace=False):
        with self.real_fdopen(descriptor, mode) as stream:
            if mode != "wb":
                yield stream
                return
            class PartialWriter:
                def write(inner, content):
                    stream.write(content[:3])
                    stream.flush()
                    if replace:
                        (self.root / "new.py").unlink()
                        (self.root / "new.py").write_bytes(b"# replacement owned by someone else\n")
                    raise OSError("/Users/alice private disk error")
            yield PartialWriter()

    def test_partial_write_failure_cleans_own_new_file_without_sensitive_error(self):
        self.real_fdopen = os.fdopen
        with patch("harness.file_creator.os.fdopen", side_effect=self.failing_writer):
            result = self.create()
        self.assertEqual(result["code"], "create_failed")
        self.assertFalse((self.root / "new.py").exists())
        self.assertNotIn("alice", json.dumps(result))

    def test_failed_write_cleanup_does_not_delete_an_external_replacement(self):
        self.real_fdopen = os.fdopen
        with patch("harness.file_creator.os.fdopen", side_effect=lambda fd, mode: self.failing_writer(fd, mode, replace=True)):
            result = self.create()
        self.assertEqual(result["code"], "create_failed")
        self.assertEqual((self.root / "new.py").read_bytes(), b"# replacement owned by someone else\n")

    def test_cleanup_failure_is_explicit_and_does_not_claim_success(self):
        self.real_fdopen = os.fdopen
        with patch("harness.file_creator.os.fdopen", side_effect=self.failing_writer), \
                patch("harness.file_creator.os.unlink", side_effect=PermissionError("private cleanup error")):
            result = self.create()
        self.assertEqual(result["code"], "creation_cleanup_failed")
        self.assertEqual((self.root / "new.py").read_bytes(), b"val")


if __name__ == "__main__":
    unittest.main()
