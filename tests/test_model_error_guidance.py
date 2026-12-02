"""Offline error guidance through real decoding, client, loop and CLI paths."""

from dataclasses import asdict
from decimal import Decimal
import io
import json
import sys
import unittest
from unittest.mock import Mock, patch

import requests

from harness.cli import main
from harness.llm_client import OpenRouterAPIError, _model_error_reason, ask_model
from test_budget_guard import BudgetFixture, reply
from test_tool_loop import assistant


def error_reply(message, *, status=404, cost=None):
    response = reply(cost, status=status)
    data = response.json()
    data["error"] = {"message": message}
    # Retain the original monetary JSON lexeme, including more than 28 digits.
    if cost is not None:
        data["usage"]["cost"] = "__COST__"
    response._content = json.dumps(data).replace('"__COST__"', cost or "null").encode()
    response.json = Mock(wraps=requests.Response.json.__get__(response))
    return response


class TestModelErrorGuidance(BudgetFixture, unittest.TestCase):
    def cli(self, response, *, budget=None):
        self.post.reset_mock(side_effect=True)
        self.post.return_value = response
        argv = ["icode", "--mode", "tools", "--model", "test/model",
                "--workspace", str(self.root), "--max-model-calls", "3"]
        if budget is not None:
            argv += ["--max-cost-usd", budget]
        output = io.StringIO()
        with patch.object(sys, "argv", argv), patch("sys.stdout", output):
            main()
        return output.getvalue()

    def assert_one_attempt(self):
        self.post.assert_called_once()
        payload = self.post.call_args.kwargs["json"]
        self.assertEqual(payload["model"], "test/model")
        self.assertIn("tools", payload)
        for key in ("models", "provider", "route"):
            self.assertNotIn(key, payload)

    def test_model_unavailable_cli_explains_and_allows_existing_selection(self):
        output = self.cli(error_reply("No endpoints found for test/model."))
        self.assertIn("The selected model is unavailable for this request.", output)
        self.assertIn("--model PROVIDER/MODEL", output)
        self.assertIn("Stop reason: api_error", output)
        self.assertIn("Model calls made: 1", output)
        self.assert_one_attempt()

    def test_tools_unavailable_cli_explains_request_capability(self):
        output = self.cli(error_reply("No endpoints found that support tool use."))
        self.assertIn("No endpoint supporting tool calls is available for this request.", output)
        self.assertIn("--model PROVIDER/MODEL", output)
        self.assertIn("Stop reason: api_error", output)
        self.assert_one_attempt()

    def test_temporary_provider_cli_explains_and_suggests_alternative(self):
        output = self.cli(error_reply("Provider is temporarily unavailable.", status=503))
        self.assertIn("OpenRouter reported provider unavailability for this request.", output)
        self.assertIn("try later or choose another model", output)
        self.assertIn("--model PROVIDER/MODEL", output)
        self.assertIn("Stop reason: api_error", output)
        self.assert_one_attempt()

    def test_recognized_forms_and_documentation_suffix(self):
        cases = {
            " No endpoints found that support tool use. To learn more about provider routing, visit: https://openrouter.ai/docs/guides/routing/provider-selection ": "tools_unavailable",
            "NO AVAILABLE MODEL PROVIDERS": "provider_unavailable",
            "Model 'test/model' does not support tool calling.": "tools_unavailable",
            'Model "test/model" was not found.': "model_unavailable",
            "No endpoints found for model test/model.": "model_unavailable",
            "Model not found.": "model_unavailable",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(_model_error_reason({"message": message}, "test/model"), expected)

    def test_status_alone_never_selects_a_specific_cause(self):
        for status in (404, 503):
            for message in (None, "Unexpected upstream failure", "No endpoints found"):
                with self.subTest(status=status, message=message):
                    output = self.cli(error_reply(message, status=status))
                    self.assertIn("no specific cause could be identified safely", output)
                    self.assertIn("--model PROVIDER/MODEL", output)
                    self.assert_one_attempt()

    def test_explicit_message_not_status_controls_classification(self):
        self.post.return_value = error_reply("No endpoints found that support tool use.", status=503)
        result = self.run_loop()
        self.assertEqual((result.stop_reason, result.api_error_reason), ("api_error", "tools_unavailable"))
        self.assert_one_attempt()

    def test_routing_constraints_and_other_model_remain_unknown(self):
        for message in (
            "No endpoints found for other/model.",
            "No endpoints found matching your data policy.",
            "No endpoints found for the requested quantizations.",
            "No endpoints found for test/model in your region.",
            "No endpoints found for test/model. Provider is temporarily unavailable.",
        ):
            with self.subTest(message=message):
                self.assertEqual(_model_error_reason({"message": message}, "test/model"), "unknown")

    def test_model_identifier_is_case_sensitive_while_prose_is_not(self):
        self.assertEqual(_model_error_reason({"message": "NO ENDPOINTS FOUND FOR test/Model."},
                                            "test/Model"), "model_unavailable")
        self.assertEqual(_model_error_reason({"message": "No endpoints found for test/Model."},
                                            "test/model"), "unknown")
        self.assertEqual(_model_error_reason({"message": "Model 'test/Model' does not support tools."},
                                            "test/model"), "unknown")

    def test_malformed_error_envelopes_are_safe_and_actionable(self):
        errors = (None, [], "private upstream text", {}, {"message": 42},
                  {"message": {}}, {"message": ""}, {"message": "x" * 2049})
        for error in errors:
            with self.subTest(error_type=type(error).__name__):
                response = reply(status=404)
                response._content = json.dumps({"error": error}).encode()
                output = self.cli(response)
                self.assertIn("Stop reason: api_error", output)
                self.assertIn("no specific cause could be identified safely", output)
                self.assertIn("--model PROVIDER/MODEL", output)
                self.assert_one_attempt()

    def test_invalid_json_and_nonobject_error_response_remain_generic(self):
        for content in (b"not JSON private content", b"[]", b"null"):
            with self.subTest(content=content):
                response = requests.Response()
                response.status_code = 503
                response._content = content
                output = self.cli(response)
                self.assertIn("Stop reason: api_error", output)
                self.assertIn("no specific cause could be identified safely", output)
                self.assertIn("--model PROVIDER/MODEL", output)
                self.assert_one_attempt()

    def test_embedded_error_on_http_success_is_still_classified(self):
        self.post.return_value = error_reply("No available providers.", status=200)
        result = self.run_loop()
        self.assertEqual((result.stop_reason, result.api_error_reason), ("api_error", "provider_unavailable"))
        self.assert_one_attempt()

    def test_untrusted_body_headers_and_exception_text_are_not_displayed(self):
        private = "private-key-sentinel /private/path Authorization: Bearer sentinel\x1b[31m"
        response = error_reply("Model not found. " + private)
        response.headers["X-Private"] = "private-header-sentinel"
        data = response.json()
        data["error"]["metadata"] = {"raw": "private-metadata-sentinel"}
        response._content = json.dumps(data).encode()
        output = self.cli(response, budget="0.1")
        for sentinel in ("private-key-sentinel", "/private/path", "Authorization", "\x1b",
                         "private-header-sentinel", "private-metadata-sentinel", "router-fake-secret"):
            self.assertNotIn(sentinel, output)
        self.assertIn("no specific cause could be identified safely", output)
        self.assert_one_attempt()

    def test_trace_and_result_exclude_raw_error_details(self):
        trace = Mock()
        self.post.return_value = error_reply("private-error-sentinel", cost="0.02")
        result = self.run_loop(trace=trace)
        self.assertEqual(result.api_error_reason, "unknown")
        self.assertNotIn("private-error-sentinel", repr(asdict(result)))
        self.assertNotIn("private-error-sentinel", repr(trace.mock_calls))
        self.assert_one_attempt()

    def test_failure_retains_exact_cost_and_error_priority_over_limits(self):
        cost = "0.123456789012345678901234567890123456789"
        self.post.return_value = error_reply("No available providers.", status=503, cost=cost)
        result = self.run_loop(limit=1)
        self.assertEqual((result.stop_reason, result.api_error_reason, result.model_calls),
                         ("api_error", "provider_unavailable", 1))
        self.assertEqual(result.accumulated_cost_usd, Decimal(cost))
        self.assertEqual(result.overrun_usd, Decimal("0.023456789012345678901234567890123456789"))
        self.assertEqual(result.cost_accounted_calls, 1)
        self.assertTrue(result.cost_complete)
        self.assert_one_attempt()

    def test_missing_or_invalid_failure_cost_does_not_override_error(self):
        for cost in (None, "null", '"0.01"', "-1", "true", "NaN"):
            with self.subTest(cost=cost):
                self.post.reset_mock()
                self.post.return_value = error_reply("Model not found.", cost=cost)
                result = self.run_loop(limit=1)
                self.assertEqual((result.stop_reason, result.api_error_reason), ("api_error", "model_unavailable"))
                self.assertEqual((result.model_calls, result.cost_accounted_calls), (1, 0))
                self.assertFalse(result.cost_complete)
                self.assert_one_attempt()

    def test_zero_failure_cost_is_available_and_counted_once(self):
        self.post.return_value = error_reply("Model not found.", cost="0")
        result = self.run_loop()
        self.assertEqual((result.model_calls, result.cost_accounted_calls), (1, 1))
        self.assertEqual(result.accumulated_cost_usd, Decimal(0))
        self.assertTrue(result.cost_complete)
        self.assertEqual(result.api_error_reason, "model_unavailable")
        self.assert_one_attempt()

    def test_success_then_failure_counts_each_attempt_once_without_retry(self):
        self.post.side_effect = [reply("0.01"), error_reply("No available providers.", cost="0.02", status=503)]
        result = self.run_loop()
        self.assertEqual((result.stop_reason, result.model_calls, result.cost_accounted_calls), ("api_error", 2, 2))
        self.assertEqual(result.accumulated_cost_usd, Decimal("0.03"))
        self.assertTrue(result.cost_complete)
        self.assertEqual(self.post.call_count, 2)
        for attempt in self.post.call_args_list:
            self.assertEqual(attempt.kwargs["json"]["model"], "test/model")

    def test_timeout_is_generic_preserving_previous_cost(self):
        self.post.side_effect = [reply("0.01"), requests.Timeout("private timeout sentinel")]
        result = self.run_loop()
        self.assertEqual((result.stop_reason, result.api_error_reason, result.model_calls), ("api_error", "unknown", 2))
        self.assertEqual((result.accumulated_cost_usd, result.cost_accounted_calls), (Decimal("0.01"), 1))
        self.assertFalse(result.cost_complete)
        self.assertEqual(self.post.call_count, 2)

    def test_preflight_failure_has_generic_reason_and_zero_attempts(self):
        with patch.dict("os.environ", {}, clear=True):
            result = self.run_loop()
        self.assertEqual((result.stop_reason, result.api_error_reason, result.model_calls), ("api_error", "unknown", 0))
        self.assertEqual(result.cost_accounted_calls, 0)
        self.post.assert_not_called()

    def test_disabled_budget_retains_attempts_and_omits_cost_accounting(self):
        self.post.return_value = error_reply("Model not found.", cost="0.02")
        result = self.run_loop(budget=None)
        self.assertEqual((result.stop_reason, result.api_error_reason, result.model_calls), ("api_error", "model_unavailable", 1))
        self.assertIsNone(result.accumulated_cost_usd)
        self.assert_one_attempt()

    def test_valid_final_without_tools_is_not_unsupported(self):
        output = self.cli(reply("0.01", message=assistant()), budget="0.1")
        self.assertIn("Stop reason: model_finished", output)
        self.assertNotIn("Model request error:", output)
        self.assertNotIn("--model PROVIDER/MODEL", output)
        self.assert_one_attempt()

    def test_test_integrity_override_does_not_carry_api_guidance(self):
        def change_tests(*args, **kwargs):
            (self.root / "tests/test_new.py").write_text("# authored inert fixture\n")
            return error_reply("Model not found.")
        self.post.side_effect = change_tests
        result = self.run_loop()
        self.assertEqual(result.stop_reason, "test_integrity_error")
        self.assertIsNone(result.api_error_reason)
        self.assert_one_attempt()

    def test_legacy_exception_text_and_reason_are_unchanged(self):
        self.post.return_value = error_reply("Model not found.")
        with self.assertRaises(OpenRouterAPIError) as caught:
            ask_model("test/model", "authored fixture request")
        self.assertEqual(str(caught.exception), "OpenRouter error 404: Model not found.")
        self.assertEqual(caught.exception.reason, "unknown")
        self.post.assert_called_once()

    def test_exception_reason_rejects_uncontrolled_values(self):
        for value in ("private raw text", [], None, 404):
            with self.subTest(value=value):
                self.assertEqual(OpenRouterAPIError("legacy text", reason=value).reason, "unknown")


if __name__ == "__main__":
    unittest.main()
