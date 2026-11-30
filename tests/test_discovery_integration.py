"""Native discovery and Respan integration with both HTTP destinations mocked."""

import copy
from contextlib import redirect_stdout
import json
import unittest
from unittest.mock import patch

from test_run_tests_tool import NativeToolFixture, assistant, call
from test_tool_loop import DIFF, AFTER
from harness.tool_loop import run_tool_loop
from harness.tracing import (
    RunTrace, MAX_SEARCH_TRACE_BYTES, MAX_RUN_SEARCH_TRACE_BYTES, _search_evidence,
)


class TestDiscoveryIntegration(NativeToolFixture):
    def search_span(self):
        return next(row for row in self.uploads[-1]["logs"] if row["span_name"] == "search_text")

    def test_discovery_to_edit_preserves_feedback_ids_approval_tests_and_call_limit(self):
        (self.root / "factorial.py").write_bytes(b"value = 1\nprint(value)\n")
        self.messages = iter([
            assistant(call("list_1", "list_files", {})),
            assistant(call("search_1", "search_text", {"query": "value"})),
            assistant(call("lines_1", "read_lines", {"path": "factorial.py", "start_line": 1, "end_line": 2}),
                      call("read_1", "read_file", {"path": "factorial.py"})),
            assistant(call("patch_1", "apply_diff", {"path": "factorial.py", "diff": DIFF})),
            assistant(),
        ])
        events = []
        with patch("builtins.input", return_value="yes") as approval, redirect_stdout(self.console):
            run = run_tool_loop("test/model", "Update the displayed value.", self.workspace,
                                max_model_calls=5, on_tool_event=events.append)
        self.assertEqual((run.stop_reason, run.model_calls), ("model_finished", 5))
        self.assertTrue(run.patch_applied)
        self.assertEqual(run.verification_status, "passed")
        self.assertEqual((self.root / "factorial.py").read_bytes(), AFTER)
        approval.assert_called_once()
        self.docker.assert_called_once()
        self.assertEqual(self.sent[0]["messages"][1], {"role": "user", "content": "Update the displayed value."})
        self.assertEqual([row["tool_call_id"] for row in run.messages if row["role"] == "tool"],
                         ["list_1", "search_1", "lines_1", "read_1", "patch_1"])
        feedback = self.sent[2]["messages"][-1]
        self.assertEqual(feedback["tool_call_id"], "search_1")
        result = json.loads(feedback["content"])
        span = self.search_span()
        self.assertEqual(span["metadata"]["search_result"]["matches"], result["matches"])
        self.assertTrue(span["metadata"]["feedback_in_model_request"])
        model = next(row for row in self.uploads[-1]["logs"]
                     if row["span_unique_id"] == span["metadata"]["model_span_id"])
        self.assertEqual(model["metadata"]["round"], 2)
        for row in self.uploads[-1]["logs"]:
            if row["span_name"] in ("list_files", "read_lines", "read_file", "apply_diff"):
                self.assertNotIn("search_result", row["metadata"])
                self.assertNotIn("factorial.py", json.dumps(row))
        self.assertNotIn("value = 1", json.dumps(events))
        self.assertNotIn("matches", json.dumps(events))

    def test_last_budget_search_is_retained_without_claiming_next_request(self):
        self.messages = iter([assistant(call("last", "search_text", {"query": "value"}))])
        run = self.run_loop(limit=1)
        self.assertEqual((run.stop_reason, run.model_calls), ("call_limit", 1))
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.tool_results(run)[0]["matches"][0]["text"], "value = 1")
        self.assertFalse(self.search_span()["metadata"]["feedback_in_model_request"])
        self.docker.assert_not_called()

    def test_empty_search_and_invalid_query_are_distinct(self):
        self.messages = iter([assistant(call("empty", "search_text", {"query": "absent"}),
                                         call("invalid", "search_text", {"query": ""})), assistant()])
        run = self.run_loop()
        self.assertEqual(self.tool_results(run)[0]["matches"], [])
        self.assertEqual(self.tool_results(run)[1]["code"], "invalid_arguments")
        spans = [row for row in self.uploads[-1]["logs"] if row["span_name"] == "search_text"]
        self.assertEqual(spans[0]["metadata"]["search_result"]["matches"], [])
        self.assertNotIn("search_result", spans[1]["metadata"])

    def test_trace_filters_content_omits_queries_and_other_discovery_content(self):
        (self.root / "factorial.py").write_text(
            '# lookup router-fake-key respan-fake-key /Users/alice/project.py\n'
            'API_KEY = "lookup arbitrary credential"\n'
            '# read-only marker not searched\n')
        self.messages = iter([assistant(call("s", "search_text", {"query": "lookup"}),
                                         call("r", "read_lines", {"path": "factorial.py", "start_line": 3, "end_line": 3})),
                              assistant()])
        self.run_loop()
        payload = json.dumps(self.uploads[-1])
        for forbidden in ("router-fake-key", "respan-fake-key", "alice", "arbitrary credential",
                          "query", "read-only marker", str(self.root), "arguments"):
            self.assertNotIn(forbidden, payload)
        self.assertIn("REDACTED", payload)
        self.assertIn("factorial.py", payload)

    def test_export_failure_does_not_repeat_search_or_model_calls(self):
        self.messages = iter([assistant(call("s", "search_text", {"query": "value"})), assistant()])
        self.export_failure = True
        run = self.run_loop()
        self.assertEqual((run.stop_reason, run.model_calls, run.tracing.code), ("model_finished", 2, "timeout"))
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(len(self.uploads), 1)
        self.assertEqual(len(self.tool_results(run)), 1)
        self.docker.assert_not_called()

    def test_range_read_does_not_bypass_snapshot_or_test_write_protection(self):
        test_path = "tests/test_visible.py"
        test_before = self.test_file.read_bytes()
        self.messages = iter([assistant(
            call("range", "read_lines", {"path": test_path, "start_line": 1, "end_line": 1}),
            call("missing_snapshot", "apply_diff", {"path": test_path, "diff": "unused"}),
            call("read", "read_file", {"path": test_path}),
            call("protected", "apply_diff", {"path": test_path, "diff": "unused"})), assistant()])
        run = self.run_loop()
        results = self.tool_results(run)
        self.assertEqual(results[1]["code"], "read_required")
        self.assertEqual(results[3]["code"], "tests_protected")
        self.assertEqual(self.test_file.read_bytes(), test_before)
        self.assertFalse(run.patch_applied)
        self.docker.assert_not_called()


class TestSearchTraceBoundary(unittest.TestCase):
    def test_only_allowlisted_fields_paths_and_types_survive(self):
        raw = {"matches": [
            {"path": "src/code.py", "line_number": 3, "text": 'value = 1 # /Users/alice/a.py', "extra": "omit me"},
            {"path": "../outside.py", "line_number": 1, "text": "outside"},
            {"path": "secrets.py", "line_number": 1, "text": "sensitive"},
            {"path": "src/code.py", "line_number": True, "text": "invalid"},
            {"path": "/home/alice/code.py", "line_number": 1, "text": "absolute"},
            {"path": "src/code.py", "line_number": 1, "text": 42},
            "not a match"], "query": "omit this query", "truncated": "not a bool", "skipped_files": True}
        original = copy.deepcopy(raw)
        evidence = _search_evidence(raw, MAX_SEARCH_TRACE_BYTES)
        self.assertEqual(len(evidence["matches"]), 1)
        self.assertEqual(evidence["matches"][0], {"path": "src/code.py", "line_number": 3,
                                                 "text": "value = 1 # [REDACTED_PATH]"})
        self.assertTrue(evidence["truncated"])
        self.assertNotIn("skipped_files", evidence)
        self.assertNotIn("query", evidence)
        self.assertEqual(raw, original)

    def test_per_span_row_text_and_serialized_byte_limits(self):
        for text in ("x" * 500, "שלום" * 125):
            raw = {"matches": [{"path": "src/code.py", "line_number": number + 1, "text": text}
                               for number in range(50)], "truncated": False, "skipped_files": 0}
            evidence = _search_evidence(raw, MAX_SEARCH_TRACE_BYTES)
            self.assertLessEqual(len(evidence["matches"]), 5)
            self.assertTrue(evidence["truncated"])
            self.assertTrue(all(len(row["text"]) <= 200 for row in evidence["matches"]))
            self.assertLessEqual(len(json.dumps(evidence, ensure_ascii=True).encode()), MAX_SEARCH_TRACE_BYTES)
        self.assertIsNone(_search_evidence(raw, 0))
        self.assertIsNone(_search_evidence(None, 2048))

    def test_per_run_budget_and_non_search_span_cannot_export_evidence(self):
        trace = RunTrace("test/model", 1)
        trace.record({"event": "model_start", "round": 1})
        trace.record({"event": "model_end", "round": 1, "attempted": True, "outcome": "success"})
        raw = {"matches": [{"path": "src/code.py", "line_number": index + 1, "text": "x" * 200}
                           for index in range(50)], "truncated": False, "skipped_files": 0}
        for index in range(20):
            trace.record({"event": "tool_start", "round": 1, "tool": "search_text", "tool_call_id": str(index)})
            trace.record({"event": "tool_end", "round": 1, "tool_call_id": str(index),
                          "outcome": "success", "search_result": raw})
        trace.record({"event": "tool_start", "round": 1, "tool": "read_file", "tool_call_id": "read"})
        trace.record({"event": "tool_end", "round": 1, "tool_call_id": "read", "outcome": "success", "search_result": raw})
        evidence = [row["metadata"]["search_result"] for row in trace.logs if "search_result" in row["metadata"]]
        self.assertLessEqual(sum(len(json.dumps(item, ensure_ascii=True).encode()) for item in evidence), MAX_RUN_SEARCH_TRACE_BYTES)
        self.assertTrue(any(row["metadata"].get("search_result_omitted") for row in trace.logs))
        self.assertNotIn("search_result", trace.logs[-1]["metadata"])

    def test_preflight_without_http_attempt_does_not_claim_feedback_was_sent(self):
        trace = RunTrace("test/model", 2)
        trace.record({"event": "model_start", "round": 1})
        trace.record({"event": "model_end", "round": 1, "attempted": True, "outcome": "success"})
        trace.record({"event": "tool_start", "round": 1, "tool": "search_text", "tool_call_id": "s"})
        trace.record({"event": "tool_end", "round": 1, "tool_call_id": "s", "outcome": "success",
                      "search_result": {"matches": [], "truncated": False, "skipped_files": 0}})
        trace.record({"event": "model_start", "round": 2})
        trace.record({"event": "model_end", "round": 2, "attempted": False, "outcome": "api_error"})
        self.assertFalse(trace.logs[-1]["metadata"]["feedback_in_model_request"])


if __name__ == "__main__":
    unittest.main()
