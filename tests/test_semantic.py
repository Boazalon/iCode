"""Offline semantic indexing tests. Fixtures are parsed text, never executed."""

import copy
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import warnings
from unittest.mock import patch

from harness.discovery import CodeDiscovery
from harness.semantic import LocalEmbedder, SemanticError, SemanticIndex
from harness.workspace import Workspace


class FakeEmbedder:
    signature = {"id": "fake", "revision": "1", "dimension": 3, "max_tokens": 32}

    def __init__(self):
        self.encoded = []

    def token_count(self, text):
        return len(text.split()) + 2  # Include fake special tokens.

    def encode(self, texts):
        self.encoded.extend(texts)
        assert all(self.token_count(text) <= self.signature["max_tokens"] for text in texts)
        return [[1 + text.lower().count(word) for word in ("apple", "multiply", "banana")]
                for text in texts]


class TestSemanticIndex(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.parent = Path(temporary.name).resolve()
        self.root = self.parent / "workspace"
        self.root.mkdir()
        self.workspace = Workspace(str(self.root))
        self.embedder = FakeEmbedder()
        self.index = SemanticIndex(self.workspace, embedder=self.embedder)
        self.cache = self.root / ".icode-cache/index.json"

    def write(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)
        return target

    def document(self):
        return json.loads(self.cache.read_text())

    def save(self, document):
        self.cache.write_text(json.dumps(document))

    def test_module_import_and_construction_do_not_import_ml_or_load_weights(self):
        code = """
import sys
from harness.semantic import SemanticIndex, LocalEmbedder
from harness.workspace import Workspace
index = SemanticIndex(Workspace(sys.argv[1]))
assert index.embedder._model is None
assert not any(name in sys.modules for name in ('torch', 'numpy', 'sentence_transformers'))
"""
        result = subprocess.run([sys.executable, "-B", "-c", code, str(self.root)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        with patch.object(LocalEmbedder, "_load", side_effect=AssertionError("unexpected model load")):
            self.assertEqual(SemanticIndex(self.workspace).refresh()["indexed_blocks"], 0)

    def test_functions_decorators_async_methods_and_top_level_blocks_have_disjoint_ranges(self):
        source = ('@decorate\nasync def apple():\n    return 1\n\n'
                  'class Box:\n    def multiply(self):\n        return 2\n\n'
                  'if __name__ == "__main__":\n    print("banana")\n')
        self.write("code.py", source)
        result = self.index.refresh()
        self.assertFalse(result["truncated"])
        blocks = self.document()["files"]["code.py"]["blocks"]
        self.assertEqual([(b["start_line"], b["end_line"]) for b in blocks], [(1, 3), (6, 7), (9, 10)])
        self.assertEqual(self.document()["signature"]["model"], self.embedder.signature)
        self.assertTrue(all(len(b["hash"]) == 64 and len(b["vector"]) == 3 for b in blocks))
        self.assertNotIn("async def", self.cache.read_text())

    def test_split_long_function_without_token_truncation_or_overlap(self):
        source = 'def long_function():\n' + ''.join(f'    value_{i} = {i}\n' for i in range(80))
        self.write("long.py", source)
        stats = self.index.refresh()
        blocks = self.document()["files"]["long.py"]["blocks"]
        covered = [n for b in blocks for n in range(b["start_line"], b["end_line"] + 1)]
        self.assertEqual(covered, list(range(1, 82)))
        self.assertGreater(len(blocks), 3)
        self.assertEqual(stats["skipped_blocks"], 0)
        self.assertTrue(all(self.embedder.token_count(text) <= 32 for text in self.embedder.encoded))
        self.assertTrue(all(b["end_line"] - b["start_line"] < 40 for b in blocks))

    def test_semicolon_and_multiline_statement_ranges_are_merged_without_duplicate_hits(self):
        self.write("code.py", 'a = (1\n); b = 2\nclass Box: c = 3; d = 4\ndef f(): return 5\n')
        self.index.refresh()
        blocks = self.document()["files"]["code.py"]["blocks"]
        self.assertEqual([(b["start_line"],b["end_line"]) for b in blocks], [(1,2),(3,3),(4,4)])
        self.assertEqual(self.index.refresh()["reused_blocks"], 3)
        hits = self.index.search("apple", limit=10)["matches"]
        self.assertEqual(len({(h["start_line"],h["end_line"]) for h in hits}), len(hits))

    def test_oversized_single_line_is_reported_and_not_embedded(self):
        self.write("large.py", 'value = "' + 'word ' * 100 + '"\n')
        result = self.index.refresh()
        self.assertTrue(result["truncated"])
        self.assertEqual(result["skipped_blocks"], 1)
        self.assertEqual(self.embedder.encoded, [])
        self.assertEqual(self.index.refresh()["skipped_blocks"], 1)

    def test_exact_token_budget_includes_special_tokens_and_fits_without_omission(self):
        source = 'value = "' + 'word ' * 27 + '"\n'
        self.assertEqual(self.embedder.token_count(source), 32)
        self.write("exact.py", source)
        result = self.index.refresh()
        self.assertEqual((result["indexed_blocks"], result["skipped_blocks"]), (1, 0))
        self.assertFalse(result["truncated"])

    def test_unicode_separators_do_not_shift_ast_line_ranges(self):
        self.write("unicode.py", 'text = "a\u2028b"\n\ndef apple():\n    return 1\n')
        self.index.refresh()
        blocks = self.document()["files"]["unicode.py"]["blocks"]
        self.assertEqual([(b["start_line"], b["end_line"]) for b in blocks], [(1, 1), (3, 4)])

    def test_crlf_source_bytes_are_preserved(self):
        source = b'def apple():\r\n    return 1\r\n'
        path = self.write("code.py", source)
        self.index.refresh()
        self.assertEqual(path.read_bytes(), source)
        self.assertEqual(self.document()["files"]["code.py"]["blocks"][0]["end_line"], 2)

    def test_cached_refresh_reuses_vectors_across_new_instances_without_tokenization(self):
        self.write("a.py", 'def apple():\n    return 1\n')
        first = self.index.refresh()
        other = FakeEmbedder()
        with patch.object(other, "token_count", side_effect=AssertionError("unchanged source retokenized")):
            second = SemanticIndex(self.workspace, embedder=other).refresh()
        self.assertEqual(first["embedded_blocks"], 1)
        self.assertEqual(second["embedded_blocks"], 0)
        self.assertEqual(second["reused_blocks"], 1)
        self.assertEqual(other.encoded, [])

    def test_add_edit_delete_refreshes_ranges_and_reuses_only_unchanged_files(self):
        self.write("a.py", 'def apple():\n    return 1\n')
        unchanged = self.write("b.py", 'def banana():\n    return 2\n')
        self.index.refresh()
        self.embedder.encoded.clear()
        self.write("a.py", '\n\ndef apple():\n    return 3\n')
        self.write("c.py", 'def multiply():\n    return 4\n')
        result = self.index.refresh()
        self.assertEqual((result["embedded_blocks"], result["reused_blocks"]), (2, 1))
        self.assertEqual(self.document()["files"]["a.py"]["blocks"][0]["start_line"], 3)
        unchanged.unlink()
        result = self.index.search("multiply")
        self.assertNotIn("b.py", self.document()["files"])
        self.assertEqual(result["matches"][0]["path"], "c.py")

    def test_deleted_now_invalid_and_now_excluded_files_never_leave_stale_hits(self):
        self.write("a.py", 'def apple():\n    return 1\n')
        self.index.refresh()
        self.write("a.py", 'def broken(\n')
        result = self.index.search("apple")
        self.assertEqual(result["matches"], [])
        self.assertTrue(result["refresh"]["truncated"])
        self.assertEqual(result["refresh"]["skipped_files"], 1)
        self.assertEqual(self.document()["files"], {})
        self.write("a.py", 'def apple():\n    return 1\n')
        self.index.refresh()
        (self.root / "evidence").mkdir()
        (self.root / "a.py").rename(self.root / "evidence/a.py")
        self.assertEqual(self.index.search("apple")["matches"], [])
        self.assertEqual(self.document()["files"], {})

    def test_cosine_ranking_distinct_blocks_and_deterministic_ties(self):
        self.write("a.py", 'def apple():\n    return "apple"\n\ndef multiply():\n    return "multiply"\n')
        self.write("b.py", 'def multiply():\n    return "multiply"\n')
        self.write("c.py", 'def banana():\n    return "banana"\n')
        result = self.index.search("multiply", limit=3)
        hits = result["matches"]
        self.assertEqual([(h["path"], h["start_line"]) for h in hits[:2]], [("a.py", 4), ("b.py", 1)])
        self.assertEqual(len({(h["path"],h["start_line"],h["end_line"]) for h in hits}), 3)
        self.assertTrue(all(-1 <= h["score"] <= 1 for h in hits))
        self.assertGreater(hits[0]["score"], hits[2]["score"])

    def test_redaction_happens_before_embedding_and_cache_contains_no_snippets(self):
        self.write("safe.py", 'def apple():\n    password = "private-sentinel"\n    return "/Users/private-person/file"\n')
        self.index.refresh()
        text = '\n'.join(self.embedder.encoded) + self.cache.read_text()
        self.assertNotIn("private-sentinel", text)
        self.assertNotIn("private-person", text)
        self.assertIn("REDACTED", '\n'.join(self.embedder.encoded))
        self.assertNotIn("def apple", self.cache.read_text())

    def test_changed_redaction_policy_invalidates_unchanged_raw_source(self):
        self.write("safe.py", 'def apple():\n    return "opaque-value"\n')
        self.index.refresh()
        self.embedder.encoded.clear()
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "opaque-value"}):
            result = self.index.refresh()
        self.assertEqual(result["embedded_blocks"], 1)
        self.assertNotIn("opaque-value", '\n'.join(self.embedder.encoded))

    def test_parsing_and_snapshot_repr_do_not_disclose_raw_sensitive_source(self):
        self.write("safe.py", r'password = "\q private-sentinel"' + '\n')
        with warnings.catch_warnings(record=True) as emitted:
            warnings.simplefilter("always")
            self.index.refresh()
        self.assertEqual(emitted, [])
        self.assertNotIn("private-sentinel", repr(self.index.discovery.python_sources()))
        self.assertNotIn("private-sentinel", str(self.embedder.encoded))

    def test_snapshot_applies_m5_exclusions_and_experiment_evidence_exclusions(self):
        excluded = ['.env', '.hidden.py', '.git/config.py', 'node_modules/a.py', 'venv/a.py',
                    'generated/a.py', 'secrets.py', 'docs/experiments/a.py', 'evidence/a.py',
                    'baseline/a.py', 'baselines/a.py', 'src/generated_file.py']
        for name in excluded:
            self.write(name, 'def bad():\n    return "forbidden-sentinel"\n')
        self.write("good.py", 'def apple():\n    return 1\n')
        self.write("tests/test_visible.py", 'def test_apple():\n    assert 1\n')
        self.write("readme.md", 'not source')
        self.index.refresh()
        self.assertEqual(set(self.document()["files"]), {"good.py", "tests/test_visible.py"})
        self.assertNotIn("forbidden-sentinel", str(self.embedder.encoded))
        discovery = CodeDiscovery(self.workspace)
        for path in excluded:
            self.assertEqual(discovery.read_lines(path, 1, 2)["status"], "error")

    def test_source_symlinks_hardlinks_and_fifo_are_never_followed(self):
        outside = self.parent / "outside.py"
        outside.write_text('def bad():\n    return "outside-sentinel"\n')
        (self.root / "linked.py").symlink_to(outside)
        os.link(outside, self.root / "hard.py")
        os.mkfifo(self.root / "fifo.py")
        self.assertEqual(self.index.refresh()["indexed_blocks"], 0)
        self.assertEqual(self.embedder.encoded, [])

    def test_parent_swap_during_snapshot_read_cannot_escape_workspace(self):
        self.write("src/code.py", 'def apple():\n    return 1\n')
        outside = self.parent / "outside"
        outside.mkdir()
        (outside / "code.py").write_text('def bad():\n    return "outside-sentinel"\n')
        original = self.index.discovery._text

        def swap(path, scan):
            (self.root / "src").rename(self.root / "old")
            (self.root / "src").symlink_to(outside, target_is_directory=True)
            return original(path, scan)

        with patch.object(self.index.discovery, "_text", side_effect=swap):
            result = self.index.refresh()
        self.assertEqual(result["indexed_blocks"], 0)
        self.assertTrue(result["truncated"])
        self.assertNotIn("outside-sentinel", str(self.embedder.encoded))

    def test_invalid_utf8_nul_and_byte_budget_report_partial_coverage(self):
        self.write("a.py", b'\xff')
        self.write("b.py", b'\0')
        self.write("c.py", 'def apple():\n    return 1\n')
        result = self.index.refresh()
        self.assertEqual((result["indexed_files"], result["skipped_files"]), (1, 2))
        with patch("harness.discovery.MAX_SCAN_BYTES", 10):
            result = self.index.search("apple")
        self.assertTrue(result["refresh"]["truncated"])
        self.assertEqual(result["matches"], [])

    def test_snapshot_limits_drop_unseen_cached_files_instead_of_serving_stale_rows(self):
        self.write("a.py", 'def apple():\n    return 1\n')
        self.write("b.py", 'def banana():\n    return 1\n')
        self.index.refresh()
        with patch("harness.discovery.MAX_FILES", 1):
            result = self.index.search("banana")
        self.assertTrue(result["refresh"]["truncated"])
        self.assertEqual(set(self.document()["files"]), {"a.py"})
        self.assertTrue(all(h["path"] == "a.py" for h in result["matches"]))

    def test_global_chunk_limit_does_not_permanently_cache_an_incomplete_file(self):
        self.write("a.py", 'def a():\n    return 1\n')
        self.write("b.py", 'def b():\n    return 2\n\ndef c():\n    return 3\n')
        with patch("harness.semantic.MAX_CHUNKS", 2):
            self.assertTrue(self.index.refresh()["truncated"])
            self.assertTrue(self.document()["files"]["b.py"]["limited"])
            (self.root / "a.py").unlink()
            result = self.index.refresh()
            self.assertEqual(result["embedded_blocks"], 2)
            self.assertEqual(len(self.document()["files"]["b.py"]["blocks"]), 2)
            self.assertFalse(result["truncated"])

    def test_model_or_chunk_version_change_reembeds(self):
        self.write("a.py", 'def apple():\n    return 1\n')
        self.index.refresh()
        document = self.document()
        document["signature"]["model"]["revision"] = "old"
        self.save(document)
        self.assertEqual(self.index.refresh()["embedded_blocks"], 1)
        with patch("harness.semantic.CHUNK_VERSION", "new-rule"):
            self.assertEqual(self.index.refresh()["embedded_blocks"], 1)

    def test_corrupt_json_or_invalid_vectors_or_ranges_are_rebuilt(self):
        self.write("a.py", 'def apple():\n    return 1\n')
        self.index.refresh()
        good = self.document()
        for field, value in [("vector", [0, 0, 0]), ("vector", [1, 2]),
                             ("vector", [math.nan, 1, 2]), ("start_line", 0),
                             ("end_line", 200), ("hash", "wrong")]:
            with self.subTest(field=field,value=value):
                broken = copy.deepcopy(good)
                broken["files"]["a.py"]["blocks"][0][field] = value
                self.save(broken)
                self.assertEqual(self.index.refresh()["embedded_blocks"], 1)
        for raw in ['{broken', '[]', '{"files":{},"files":{}}']:
            self.cache.write_text(raw)
            self.assertEqual(self.index.refresh()["embedded_blocks"], 1)

    def test_untrusted_cache_cannot_inject_paths_not_in_current_snapshot(self):
        self.write("a.py", 'def apple():\n    return 1\n')
        self.index.refresh()
        document = self.document()
        document["files"]["../outside.py"] = copy.deepcopy(document["files"]["a.py"])
        self.save(document)
        hits = self.index.search("apple")["matches"]
        self.assertEqual([h["path"] for h in hits], ["a.py"])
        self.assertEqual(set(self.document()["files"]), {"a.py"})

    def test_cache_read_and_write_sizes_are_bounded(self):
        self.write("a.py", 'def apple():\n    return 1\n')
        self.index.refresh()
        original = self.cache.read_bytes()
        self.cache.write_bytes(b' ' * 2000)
        with patch("harness.semantic.MAX_CACHE_BYTES", 1500):
            self.assertEqual(self.index.refresh()["embedded_blocks"], 1)
        self.assertLess(self.cache.stat().st_size, 1500)
        with patch("harness.semantic.MAX_CACHE_BYTES", 1):
            result = self.index.search("apple")
        self.assertEqual(result["code"], "index_limit")
        self.assertEqual(self.cache.read_bytes(), original)

    def test_unsafe_cache_directory_or_file_fails_without_touching_target(self):
        outside = self.parent / "other"
        outside.mkdir()
        target = outside / "index.json"
        target.write_text('outside-sentinel')
        directory = self.root / ".icode-cache"
        directory.symlink_to(outside, target_is_directory=True)
        self.assertEqual(self.index.search("apple")["status"], "error")
        directory.unlink()
        directory.mkdir()
        for kind in ("symlink", "hardlink", "fifo"):
            with self.subTest(kind=kind):
                if kind == "symlink": self.cache.symlink_to(target)
                elif kind == "hardlink": os.link(target, self.cache)
                else: os.mkfifo(self.cache)
                self.assertEqual(self.index.search("apple")["status"], "error")
                self.assertEqual(target.read_text(), 'outside-sentinel')
                self.cache.unlink()

    def test_failed_embedding_or_atomic_replace_preserves_cache_and_returns_no_stale_hits(self):
        self.write("a.py", 'def apple():\n    return 1\n')
        self.index.refresh()
        old = self.cache.read_bytes()
        self.write("a.py", 'def banana():\n    return 2\n')
        with patch.object(self.embedder, "encode", side_effect=SemanticError("embedding_failed")):
            self.assertEqual(self.index.search("apple")["matches"], [])
        self.assertEqual(self.cache.read_bytes(), old)
        with patch("harness.semantic.os.replace", side_effect=OSError("/private/source sentinel")):
            result = self.index.search("apple")
        self.assertEqual(result, {"status":"error", "code":"cache_unavailable", "matches":[]})
        self.assertEqual(self.cache.read_bytes(), old)
        self.assertEqual(list(self.cache.parent.iterdir()), [self.cache])

    def test_exclusive_temp_collision_never_deletes_an_existing_file(self):
        self.write("a.py", 'def apple():\n    return 1\n')
        self.index.refresh()
        old = self.cache.read_bytes()
        collision = self.write(".icode-cache/index-collision.tmp", 'keep-this-file')
        self.write("a.py", 'def banana():\n    return 2\n')
        with patch("harness.semantic.uuid4") as identifier:
            identifier.return_value.hex = "collision"
            self.assertEqual(self.index.search("apple")["code"], "cache_unavailable")
        self.assertEqual(collision.read_text(), 'keep-this-file')
        self.assertEqual(self.cache.read_bytes(), old)

    def test_invalid_arguments_do_not_scan_or_load_and_oversized_queries_are_explicit(self):
        with patch.object(self.index.discovery, "python_sources", side_effect=AssertionError("unexpected scan")):
            for query in (None, '', ' ', 'a\nb', 'x' * 201):
                self.assertEqual(self.index.search(query)["code"], "invalid_arguments")
            self.assertEqual(self.index.search("ok", limit=True)["code"], "invalid_arguments")
            self.assertEqual(self.index.search('word ' * 31)["code"], "query_too_long")

    def test_missing_optional_model_returns_controlled_error_without_download(self):
        with patch("harness.semantic.MODEL_CACHE", self.parent / "not-installed"):
            result = SemanticIndex(self.workspace).search("apple")
        self.assertEqual(result, {"status":"error", "code":"model_unavailable", "matches":[]})


if __name__ == "__main__":
    unittest.main()
