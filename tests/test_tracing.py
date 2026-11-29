import copy
import io
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import requests

with patch("dotenv.load_dotenv"):
    from harness.cli import main
    from harness.llm_client import API_URL
    from harness.tool_loop import run_tool_loop

from harness.diagnostics import redact_secrets
from harness.tracing import MAX_SPANS, RESPAN_URL, TRACE_TIMEOUT, RunTrace
from harness.workspace import Workspace
from test_tool_loop import BEFORE, AFTER, assistant, call, patch_call
from runner_fixtures import passed_test_run


class TestRespanTracing(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        (self.root / "tests").mkdir()
        self.target = self.root / "factorial.py"
        self.target.write_bytes(BEFORE)
        self.workspace = Workspace(str(self.root))
        runner = patch("harness.tools.run_demo_tests", side_effect=passed_test_run)
        runner.start()
        self.addCleanup(runner.stop)
        env = patch.dict("os.environ", {"OPENROUTER_API_KEY": "router-fake-secret",
                                        "RESPAN_API_KEY": "respan-fake-secret"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        http = patch("requests.post")
        self.post = http.start()
        self.addCleanup(http.stop)
        approval = patch("builtins.input", return_value="yes")
        self.approval = approval.start()
        self.addCleanup(approval.stop)
        output = patch("builtins.print")
        output.start()
        self.addCleanup(output.stop)
        self.uploads = []
        self.model_requests = []
        self.messages = iter([assistant(call()), assistant()])
        self.export_failure = None
        self.export_body = None
        self.export_status = 201
        self.post.side_effect = self.respond

    def respond(self, url, **kwargs):
        if url == API_URL:
            self.model_requests.append(copy.deepcopy(kwargs))
            message = next(self.messages)
            if isinstance(message, Exception):
                raise message
            response = Mock(ok=True, status_code=200)
            response.json.return_value = {"model": "test/model", "usage": {
                "prompt_tokens": 20, "completion_tokens": 4}, "choices": [{
                    "finish_reason": "tool_calls" if message.get("tool_calls") else "stop",
                    "message": message}]}
            return response
        self.assertEqual(url, RESPAN_URL)
        self.uploads.append(copy.deepcopy(kwargs))
        if self.export_failure:
            raise self.export_failure
        response = Mock(status_code=self.export_status)
        response.json.return_value = self.export_body if self.export_body is not None else {
            "success_count": len(kwargs["json"]["logs"]), "error_count": 0, "errors": []}
        return response

    def run_loop(self, limit=5, request="private prompt sentinel", trace=None):
        return run_tool_loop("test/model", request, self.workspace, max_model_calls=limit, trace=trace)

    def rows(self):
        return self.uploads[-1]["json"]["logs"]

    def test_trace_model_tool_linkage_and_original_call_id(self):
        run = self.run_loop()
        rows = self.rows()
        root = rows[0]
        models = [r for r in rows if r["log_type"] == "chat"]
        tool, = [r for r in rows if r["log_type"] == "tool"]
        self.assertEqual(len(rows), 4)
        self.assertEqual({r["trace_unique_id"] for r in rows}, {run.tracing.trace_id})
        self.assertEqual(len({r["span_unique_id"] for r in rows}), 4)
        self.assertEqual(tool["metadata"]["model_span_id"], models[0]["span_unique_id"])
        self.assertEqual(tool["metadata"]["tool_call_id"], "read_1")
        self.assertEqual(tool["metadata"]["round"], 1)
        for row in rows[1:]:
            self.assertEqual(row["span_parent_id"], root["span_unique_id"])
            self.assertLessEqual(root["start_time"], row["start_time"])
            self.assertGreaterEqual(root["timestamp"], row["timestamp"])
            self.assertGreaterEqual(row["latency"], 0)
        self.assertEqual(models[0]["prompt_tokens"], 20)
        self.assertEqual(models[0]["completion_tokens"], 4)
        self.assertNotIn("completion_tokens", tool)
        self.assertEqual(run.tracing.status, "accepted")

    def test_separate_destinations_credentials_and_bounded_bulk_request(self):
        self.run_loop()
        self.assertEqual(len(self.model_requests), 2)
        self.assertEqual(len(self.uploads), 1)
        for request in self.model_requests:
            self.assertEqual(request["headers"]["Authorization"], "Bearer router-fake-secret")
            self.assertNotIn("respan-fake-secret", json.dumps(request))
        uploaded = self.uploads[0]
        self.assertEqual(uploaded["headers"]["Authorization"], "Bearer respan-fake-secret")
        self.assertNotIn("router-fake-secret", json.dumps(uploaded))
        self.assertEqual(uploaded["timeout"], TRACE_TIMEOUT)
        self.assertFalse(uploaded["allow_redirects"])

    def test_multiple_rounds_and_tools_retain_causal_links_and_statuses(self):
        self.messages = iter([assistant(call(), patch_call()), assistant(call("read_again")), assistant()])
        run = self.run_loop()
        tools = [r for r in self.rows() if r["log_type"] == "tool"]
        models = [r for r in self.rows() if r["log_type"] == "chat"]
        self.assertEqual([r["metadata"]["tool_call_id"] for r in tools], ["read_1", "patch_1", "read_again"])
        self.assertEqual([r["metadata"]["model_span_id"] for r in tools],
                         [models[0]["span_unique_id"], models[0]["span_unique_id"], models[1]["span_unique_id"]])
        self.assertEqual([r["metadata"]["round"] for r in models], [1, 2, 3])
        self.assertEqual(run.model_calls, 3)
        self.assertTrue(run.patch_applied)
        self.assertEqual(self.target.read_bytes(), AFTER)

    def test_limit_exports_final_tool_results_without_extra_model_call(self):
        run = self.run_loop(1)
        self.assertEqual((run.stop_reason, run.model_calls), ("call_limit", 1))
        self.assertEqual(len(self.model_requests), 1)
        self.assertEqual(len(self.uploads), 1)
        self.assertEqual(self.rows()[0]["metadata"]["outcome"], "call_limit")
        self.assertEqual(self.rows()[0]["metadata"]["model_calls"], 1)

    def test_sensitive_content_and_keys_are_absent_from_all_export_fields(self):
        self.target.write_bytes(BEFORE + b"# private source sentinel\n")
        final = assistant()
        final["content"] = "private response sentinel router-fake-secret respan-fake-secret"
        secret_call = call("respan-fake-secret", arguments={"path": "factorial.py"})
        bad = call("bad", "apply_diff", {"path": "factorial.py", "diff": "private diff sentinel"})
        self.messages = iter([assistant(secret_call, bad), final])
        run = self.run_loop(request="private prompt sentinel router-fake-secret")
        serialized = json.dumps(self.uploads[0]["json"])
        for forbidden in ("private source sentinel", "private prompt sentinel", "private diff sentinel",
                          "private response sentinel", "router-fake-secret", "respan-fake-secret",
                          "Authorization", "factorial.py", str(self.root), "arguments", "content"):
            self.assertNotIn(forbidden, serialized)
        self.assertIn("[REDACTED]", serialized)
        self.assertEqual(run.messages[2]["tool_calls"][0]["id"], "respan-fake-secret")
        self.assertIn("private source sentinel", run.messages[3]["content"])

    def test_allowlisted_payload_omits_extra_nested_event_fields(self):
        trace = RunTrace("test/model", 1)
        trace.record({"event": "model_start", "round": 1,
                      "prompt": {"nested": "private nested sentinel"}})
        trace.record({"event": "model_end", "round": 1, "attempted": True,
                      "outcome": "success", "completion_tokens": 7,
                      "headers": {"Authorization": "router-fake-secret"}})
        trace.finish(stop_reason="model_finished", model_calls=1)
        self.assertNotIn("private nested sentinel", json.dumps(self.rows()))
        self.assertNotIn("headers", json.dumps(self.rows()))
        allowed = {"unique_id", "span_unique_id", "trace_unique_id", "span_name", "span_workflow_name",
                   "log_type", "model", "start_time", "timestamp", "latency", "metadata",
                   "span_parent_id", "status_code", "prompt_tokens", "completion_tokens"}
        for row in self.rows():
            self.assertLessEqual(set(row), allowed)

    def test_missing_respan_key_disables_export_without_changing_loop(self):
        with patch.dict("os.environ", {"RESPAN_API_KEY": ""}):
            run = self.run_loop()
        self.assertEqual((run.tracing.status, run.tracing.code), ("disabled", "missing_key"))
        self.assertEqual((run.stop_reason, run.model_calls), ("model_finished", 2))
        self.assertEqual(self.uploads, [])

    def test_timeout_and_network_error_do_not_retry_or_change_approved_patch(self):
        for failure, code in ((requests.Timeout("private timeout sentinel"), "timeout"),
                              (requests.ConnectionError("private error sentinel"), "network_error")):
            with self.subTest(code=code):
                self.target.write_bytes(BEFORE)
                self.messages = iter([assistant(call(), patch_call()), assistant()])
                self.uploads.clear()
                self.model_requests.clear()
                self.export_failure = failure
                run = self.run_loop()
                self.assertEqual((run.stop_reason, run.model_calls), ("model_finished", 2))
                self.assertTrue(run.patch_applied)
                self.assertEqual(self.target.read_bytes(), AFTER)
                self.assertEqual(run.tracing.code, code)
                self.assertEqual(len(self.uploads), 1)
                self.assertEqual(len(self.model_requests), 2)
                self.assertNotIn("private", repr(run.tracing))

    def test_http_error_is_separate_and_not_retried(self):
        self.export_status = 403
        self.export_body = {"error": "private server sentinel"}
        run = self.run_loop()
        self.assertEqual(run.tracing.code, "http_error")
        self.assertEqual(run.stop_reason, "model_finished")
        self.assertEqual(len(self.uploads), 1)

    def test_partial_success_acknowledgement_is_not_reported_as_success(self):
        self.export_body = {"success_count": 3, "error_count": 1,
                            "errors": [{"index": 1, "error": "private rejection sentinel"}]}
        run = self.run_loop()
        self.assertEqual((run.tracing.status, run.tracing.code), ("error", "partial_failure"))
        self.assertEqual(run.stop_reason, "model_finished")
        self.assertNotIn("private", repr(run.tracing))

    def test_malformed_acknowledgements_are_rejected(self):
        for body in ([], {}, {"success_count": True, "error_count": 0, "errors": []},
                     {"success_count": 99, "error_count": 0, "errors": []},
                     {"success_count": 3, "error_count": 1, "errors": []},
                     {"success_count": 4, "error_count": 0, "errors": "bad"}):
            with self.subTest(body=body):
                self.messages = iter([assistant(call()), assistant()])
                self.export_body = body
                self.assertEqual(self.run_loop().tracing.code, "invalid_response")

    def test_invalid_json_acknowledgement_is_rejected(self):
        for error in (ValueError("private malformed sentinel"),
                      requests.exceptions.JSONDecodeError("malformed", "not-json", 0)):
            with self.subTest(error=type(error).__name__):
                self.messages = iter([assistant(call()), assistant()])

                def invalid_json(url, **kwargs):
                    response = self.respond(url, **kwargs)
                    if url == RESPAN_URL:
                        response.json.side_effect = error
                    return response

                self.post.side_effect = invalid_json
                self.assertEqual(self.run_loop().tracing.code, "invalid_response")

    def test_model_api_and_protocol_errors_are_traced_without_details(self):
        for protocol in (True, False):
            with self.subTest(protocol=protocol):
                self.messages = iter([assistant()])
                original = self.respond

                def fail_model(url, **kwargs):
                    response = original(url, **kwargs)
                    if url == API_URL:
                        response.ok = protocol
                        response.status_code = 200 if protocol else 429
                        response.json.return_value = {} if protocol else {"error": {"message": "private sentinel"}}
                    return response

                self.post.side_effect = fail_model
                run = self.run_loop()
                expected = "protocol_error" if protocol else "api_error"
                self.assertEqual(run.stop_reason, expected)
                self.assertEqual(self.rows()[1]["metadata"]["outcome"], expected)
                self.assertEqual(self.rows()[0]["metadata"]["outcome"], expected)
                self.assertNotIn("private sentinel", json.dumps(self.rows()))

    def test_cancelled_patch_is_traced_as_cancelled(self):
        self.approval.return_value = "n"
        self.messages = iter([assistant(call(), patch_call()), assistant()])
        run = self.run_loop()
        tool = next(row for row in self.rows() if row["span_name"] == "apply_diff")
        self.assertEqual(tool["metadata"]["outcome"], "cancelled")
        self.assertTrue(run.patch_cancelled)
        self.assertFalse(run.patch_applied)
        self.assertEqual(self.target.read_bytes(), BEFORE)

    def test_preflight_failure_has_no_fake_model_attempt_span(self):
        with patch.dict("os.environ", {"OPENROUTER_API_KEY": ""}):
            run = self.run_loop()
        self.assertEqual(run.model_calls, 0)
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.rows()[0]["metadata"]["outcome"], "api_error")

    def test_recording_and_unexpected_export_errors_do_not_change_loop(self):
        for method in ("record", "finish"):
            with self.subTest(method=method):
                self.messages = iter([assistant(call(), patch_call()), assistant()])
                self.target.write_bytes(BEFORE)
                trace = RunTrace("test/model", 5)
                with patch.object(trace, method, side_effect=RuntimeError("private sentinel")):
                    run = self.run_loop(trace=trace)
                self.assertEqual(run.tracing.code, "recording_error")
                self.assertEqual(run.stop_reason, "model_finished")
                self.assertEqual(self.target.read_bytes(), AFTER)

    def test_span_limit_fails_export_without_truncating_claim_of_success(self):
        trace = RunTrace("test/model", MAX_SPANS)
        for number in range(MAX_SPANS):
            trace.record({"event": "model_start", "round": number + 1})
            trace.record({"event": "model_end", "round": number + 1,
                          "attempted": True, "outcome": "success"})
        result = trace.finish(stop_reason="call_limit", model_calls=MAX_SPANS)
        self.assertEqual(result.code, "too_many_spans")
        self.assertEqual(len(trace.logs), MAX_SPANS)
        self.assertEqual(self.uploads, [])

    def test_unsafe_model_or_tool_call_labels_are_omitted(self):
        trace = RunTrace("private code\nprint(1)", 1)
        self.messages = iter([assistant(call("private code\nprint(2)"))])
        self.run_loop(1, trace=trace)
        payload = json.dumps(self.rows())
        self.assertIn("unknown_model", payload)
        self.assertIn("omitted_id", payload)
        self.assertNotIn("private code", payload)

    def test_redaction_covers_both_keys_in_nested_values_without_mutating_input(self):
        from harness.tracing import _redact
        original = {"nested": [{"value": "router-fake-secret respan-fake-secret"}]}
        self.assertEqual(_redact(original), {"nested": [{"value": "[REDACTED] [REDACTED]"}]})
        self.assertIn("respan-fake-secret", original["nested"][0]["value"])
        self.assertEqual(redact_secrets("router-fake-secret respan-fake-secret"), "[REDACTED] [REDACTED]")

    def test_cli_reports_tracing_warning_separately_from_edit_success(self):
        self.messages = iter([assistant(call(), patch_call()), assistant()])
        self.export_failure = requests.Timeout("private timeout sentinel")
        self.approval.side_effect = ["Update factorial.py.", "yes"]
        output = io.StringIO()
        args = ["icode", "--mode", "tools", "--model", "test/model", "--workspace", str(self.root)]
        import builtins
        def capture(*values, **kwargs):
            output.write(" ".join(str(value) for value in values) + "\n")
        with patch("sys.argv", args), patch.object(builtins, "print", side_effect=capture):
            main()
        shown = output.getvalue()
        self.assertIn("Stop reason: model_finished", shown)
        self.assertIn("Patch applied: yes", shown)
        self.assertIn("Tracing warning: timeout", shown)
        self.assertNotIn("private timeout sentinel", shown)
        self.assertEqual(self.target.read_bytes(), AFTER)

    def test_missing_or_invalid_token_counts_are_not_invented(self):
        trace = RunTrace("test/model", 1)
        trace.record({"event": "model_start", "round": 1})
        trace.record({"event": "model_end", "round": 1, "attempted": True,
                      "outcome": "success", "prompt_tokens": True, "completion_tokens": -1})
        trace.finish(stop_reason="model_finished", model_calls=1)
        model = self.rows()[1]
        self.assertNotIn("prompt_tokens", model)
        self.assertNotIn("completion_tokens", model)

    def test_interruption_closes_model_span_and_still_exports(self):
        original = self.respond

        def interrupt(url, **kwargs):
            if url == API_URL:
                raise KeyboardInterrupt()
            return original(url, **kwargs)

        self.post.side_effect = interrupt
        run = self.run_loop()
        self.assertEqual((run.stop_reason, run.model_calls), ("user_interrupted", 1))
        self.assertEqual(run.tracing.status, "accepted")
        self.assertEqual(self.rows()[1]["metadata"]["outcome"], "user_interrupted")
        self.assertLessEqual(self.rows()[1]["timestamp"], self.rows()[0]["timestamp"])

    def test_cli_reports_accepted_ingestion_without_claiming_dashboard_verification(self):
        self.messages = iter([assistant()])
        output = []
        args = ["icode", "--mode", "tools", "--model", "test/model", "--workspace", str(self.root)]
        with patch("sys.argv", args), patch("builtins.print", side_effect=lambda value: output.append(str(value))):
            main()
        self.assertTrue(any("Trace accepted by Respan:" in line for line in output))
        self.assertTrue(any("dashboard verification pending" in line for line in output))


if __name__ == "__main__":
    unittest.main()
