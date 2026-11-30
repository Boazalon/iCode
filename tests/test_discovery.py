"""Discovery fixtures are inert bytes; no generated program executes on the host."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from harness.discovery import (
    CodeDiscovery, MAX_RESULT_BYTES, MAX_FILE_BYTES, filtered_line, permitted_path,
)
from harness.tools import WorkspaceTools
from harness.workspace import Workspace


class TestCodeDiscovery(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.parent = Path(temporary.name).resolve()
        self.root = self.parent / "demo"
        self.root.mkdir()
        self.workspace = Workspace(str(self.root))
        self.discovery = CodeDiscovery(self.workspace)
        self.tools = WorkspaceTools(self.workspace)
        environment = patch.dict("os.environ", {"OPENROUTER_API_KEY": "router-fake-secret",
                                               "RESPAN_API_KEY": "respan-fake-secret"}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)

    def write(self, path, content="needle\n"):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
        return target

    def test_recursive_relative_listing_is_sorted_and_includes_visible_tests(self):
        for path in ("z.py", "src/b.py", "src/a.py", "tests/test_math.py", "README.md"):
            self.write(path)
        self.assertEqual(self.tools.execute("list_files", {}), {
            "status": "success", "files": ["README.md", "src/a.py", "src/b.py", "tests/test_math.py", "z.py"],
            "truncated": False, "skipped_files": 0})

    def test_all_discovery_entry_points_share_exclusions(self):
        excluded = (
            ".env", ".env.example", ".hidden.py", ".git/config.py", ".venv/lib.py",
            "venv/lib.py", "env/lib.py", "node_modules/lib.py", "vendor/lib.py",
            "site-packages/lib.py", "__pycache__/cached.py", "pkg.egg-info/data.txt",
            "dist/app.py", "build/app.py", "target/app.py", "out/app.py", "output/app.py",
            "generated/app.py", "cache/data.json", "logs/log.txt", "coverage/report.json",
            "secrets.json", "credentials.txt", "passwords.yaml", "api_key.py", "auth.py",
            "personal/data.json", "private/data.txt", "users/alice/module.py",
            "src/secrets.py", "src/access_token.json", "src/generated_app.py",
            "src/app_generated.py", "src/app_pb2.py", "src/app.generated.py",
            "package-lock.json", "cert.pem", "key.key", "data.bin", "compiled.pyc",
        )
        for path in excluded:
            self.write(path)
        self.write("safe.py")
        self.assertEqual(self.discovery.list_files()["files"], ["safe.py"])
        self.assertEqual([row["path"] for row in self.discovery.search_text("needle")["matches"]], ["safe.py"])
        for path in excluded:
            with self.subTest(path=path):
                self.assertEqual(self.discovery.read_lines(path, 1, 1)["status"], "error")

    def test_read_lines_is_one_based_inclusive_and_preserves_indentation(self):
        source = "first\r\n    שלום\r\n\r\nlast"
        target = self.write("src/code.py", source)
        result = self.tools.execute("read_lines", {"path": "src/code.py", "start_line": 2, "end_line": 4})
        self.assertEqual(result, {"status": "success", "path": "src/code.py", "lines": [
            {"line_number": 2, "text": "    שלום"}, {"line_number": 3, "text": ""},
            {"line_number": 4, "text": "last"}], "truncated": False})
        self.assertEqual(target.read_bytes(), source.encode())

    def test_empty_files_and_ranges_after_eof(self):
        for content in ("", "one\n"):
            self.write("a.py", content)
            result = self.discovery.read_lines("a.py", 10, 20)
            self.assertEqual(result["lines"], [])
            self.assertFalse(result["truncated"])
            self.assertEqual(self.discovery.search_text("absent")["matches"], [])

    def test_search_is_case_sensitive_literal_and_one_hit_per_line(self):
        self.write("a.py", "a.*b twice a.*b\naZZb\nA.*B\n")
        self.write("src/b.py", "a.*b")
        result = self.tools.execute("search_text", {"query": "a.*b"})
        self.assertEqual(result["matches"], [
            {"path": "a.py", "line_number": 1, "text": "a.*b twice a.*b"},
            {"path": "src/b.py", "line_number": 1, "text": "a.*b"}])
        self.assertFalse(result["truncated"])

    def test_path_aliases_absolute_paths_and_traversal_are_rejected(self):
        self.write("safe.py")
        for path in ("", ".", "../safe.py", "src/../safe.py", "./safe.py", "src//safe.py",
                     str(self.root / "safe.py"), "C:/Users/alice/safe.py", "bad\0.py", "bad\n.py", "bad name.py"):
            with self.subTest(path=path):
                result = self.discovery.read_lines(path, 1, 1)
                self.assertEqual(result["status"], "error")
                self.assertNotIn(str(self.root), json.dumps(result))
        self.assertEqual(self.discovery.read_lines("missing.py", 1, 1)["status"], "error")

    def test_symlinks_and_hardlinks_never_disclose_content(self):
        outside = self.parent / "outside.py"
        outside.write_text("outside sentinel\n")
        safe = self.write("safe.py", "inside\n")
        (self.root / "outside.py").symlink_to(outside)
        (self.root / "alias.py").symlink_to(safe)
        (self.root / "external").symlink_to(self.parent, target_is_directory=True)
        (self.root / "internal").symlink_to(self.root, target_is_directory=True)
        os.link(outside, self.root / "hard.py")
        self.assertEqual(self.discovery.list_files()["files"], ["safe.py"])
        for path in ("outside.py", "alias.py", "external/outside.py", "internal/safe.py", "hard.py"):
            self.assertEqual(self.discovery.read_lines(path, 1, 1)["status"], "error")
        self.assertEqual(self.discovery.search_text("outside")["matches"], [])
        self.assertEqual(outside.read_text(), "outside sentinel\n")

    def test_parent_symlink_swapped_during_open_is_rejected(self):
        self.write("src/a.py")
        outside = self.parent / "other"
        outside.mkdir()
        (outside / "a.py").write_text("outside sentinel")
        original = self.discovery._directory

        def swap(parts=()):
            (self.root / "src").rename(self.root / "old")
            (self.root / "src").symlink_to(outside, target_is_directory=True)
            return original(parts)

        with patch.object(self.discovery, "_directory", side_effect=swap):
            self.assertEqual(self.discovery.read_lines("src/a.py", 1, 1)["status"], "error")

    def test_special_files_do_not_block_or_appear(self):
        os.mkfifo(self.root / "pipe.py")
        self.assertEqual(self.discovery.list_files()["files"], [])
        self.assertEqual(self.discovery.read_lines("pipe.py", 1, 1)["status"], "error")
        self.assertEqual(self.discovery.search_text("anything")["matches"], [])

    def test_binary_invalid_utf8_and_large_files_are_skipped_explicitly(self):
        self.write("binary.py", b"needle\0\n")
        self.write("invalid.txt", b"needle\xff")
        self.write("large.py", b"x" * (MAX_FILE_BYTES + 1))
        result = self.discovery.search_text("needle")
        self.assertEqual(result["matches"], [])
        self.assertTrue(result["truncated"])
        self.assertEqual(result["skipped_files"], 3)
        for path in ("binary.py", "invalid.txt", "large.py"):
            self.assertEqual(self.discovery.read_lines(path, 1, 1)["status"], "error")

    def test_strict_argument_schemas_are_enforced_before_io(self):
        cases = [("list_files", {"path": "."}), ("list_files", None),
                 ("search_text", {}), ("search_text", {"query": "a", "regex": True}),
                 ("search_text", {"query": 1}), ("search_text", {"query": ""}),
                 ("search_text", {"query": "x" * 201}), ("search_text", {"query": "a\nb"}),
                 ("read_lines", {"path": "a.py", "start_line": 1}),
                 ("read_lines", {"path": "a.py", "start_line": 1, "end_line": 1, "root": "/"})]
        for start, end in ((True, 1), (1, True), (1.0, 2), (0, 1), (-1, 1), (2, 1), (1, 201), ("1", 1)):
            cases.append(("read_lines", {"path": "a.py", "start_line": start, "end_line": end}))
        with patch.object(self.tools.discovery, "_text", side_effect=AssertionError("Unexpected I/O")):
            for name, arguments in cases:
                with self.subTest(name=name, arguments=arguments):
                    self.assertEqual(self.tools.execute(name, arguments)["code"], "invalid_arguments")

    def test_discovery_does_not_capture_edit_snapshot(self):
        self.write("a.py", "value = 1\n")
        self.tools.execute("read_lines", {"path": "a.py", "start_line": 1, "end_line": 1})
        self.tools.execute("search_text", {"query": "value"})
        self.tools.execute("list_files", {})
        result = self.tools.execute("apply_diff", {"path": "a.py", "diff": "not used"})
        self.assertEqual(result["code"], "read_required")

    def test_filter_credentials_assignments_personal_paths_and_controls_before_clipping(self):
        lines = ["# router-fake-secret respan-fake-secret sk-fakecredential123",
                 'API_KEY = "arbitrary private value"', '"password": "another private value",',
                 '# /Users/alice/project.py /home/bob/code.py C:\\Users\\bob\\code.py ~/private.py',
                 '# Bearer opaque-credential', '# needle\x1b[2J']
        self.write("a.py", "\n".join(lines))
        read = self.discovery.read_lines("a.py", 1, len(lines))
        payload = json.dumps(read)
        for sensitive in ("router-fake-secret", "respan-fake-secret", "sk-fakecredential123",
                          "arbitrary private value", "another private value", "alice", "bob", "opaque-credential", "\\u001b"):
            self.assertNotIn(sensitive, payload)
        for query in ("API_KEY", "alice", "Bearer"):
            self.assertEqual(len(self.discovery.search_text(query)["matches"]), 1)
        self.assertIn("REDACTED", payload)
        self.write("long.py", "x" * 490 + " sk-" + "a" * 80)
        text = self.discovery.read_lines("long.py", 1, 1)["lines"][0]["text"]
        self.assertNotIn("sk-", text)

    def test_file_row_match_line_and_serialized_size_limits(self):
        for index in range(4):
            self.write(f"f{index}.py", "needle\n" * 5)
        with patch("harness.discovery.MAX_FILES", 2):
            result = self.discovery.list_files()
        self.assertEqual(len(result["files"]), 2)
        self.assertTrue(result["truncated"])
        with patch("harness.discovery.MAX_MATCHES", 3):
            result = self.discovery.search_text("needle")
        self.assertEqual(len(result["matches"]), 3)
        self.assertTrue(result["truncated"])
        self.write("wide.py", ("שלום" * 100 + "\n") * 200)
        for result in (self.discovery.read_lines("wide.py", 1, 200), self.discovery.search_text("שלום")):
            self.assertTrue(result["truncated"])
            self.assertLessEqual(len(json.dumps(result, ensure_ascii=True).encode()), MAX_RESULT_BYTES)

    def test_entry_byte_and_depth_budgets_report_incompleteness(self):
        for index in range(4):
            self.write(f"f{index}.py", "needle\n")
        with patch("harness.discovery.MAX_ENTRIES", 2):
            self.assertTrue(self.discovery.list_files()["truncated"])
        with patch("harness.discovery.MAX_SCAN_BYTES", 7):
            result = self.discovery.search_text("needle")
        self.assertEqual(len(result["matches"]), 1)
        self.assertTrue(result["truncated"])
        self.write("a/b/c.py")
        with patch("harness.discovery.MAX_DEPTH", 2):
            self.assertTrue(self.discovery.list_files()["truncated"])
            self.assertEqual(self.discovery.read_lines("a/b/c.py", 1, 1)["status"], "error")

    def test_os_errors_are_fixed_and_do_not_expose_private_details(self):
        self.write("a.py")
        with patch("harness.discovery.os.open", side_effect=PermissionError("/Users/alice secret sentinel")):
            results = [self.discovery.list_files(), self.discovery.search_text("needle"),
                       self.discovery.read_lines("a.py", 1, 1)]
        self.assertTrue(results[0]["truncated"])
        self.assertTrue(results[1]["truncated"])
        self.assertEqual(results[2]["status"], "error")
        self.assertNotIn("alice", json.dumps(results))

    def test_filter_is_idempotent_and_known_secret_paths_are_hidden(self):
        text = '# /Users/alice/code.py sk-fakekey123'
        self.assertEqual(filtered_line(filtered_line(text)), filtered_line(text))
        self.assertFalse(permitted_path("router-fake-secret.py"))


if __name__ == "__main__":
    unittest.main()
