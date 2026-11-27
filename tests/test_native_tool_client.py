import copy
import unittest
from unittest.mock import patch

import requests

# Keep local secrets out of this offline test module.
with patch("dotenv.load_dotenv"):
    from harness.llm_client import (
        API_URL, ModelMetrics, ask_model_with_tools, generate_python_code, generate_unified_diff,
    )


def tool_call(call_id="call_1", name="read_file", arguments='{"path":"factorial.py"}'):
    return {"id": call_id, "type": "function",
            "function": {"name": name, "arguments": arguments}}


class TestNativeToolClient(unittest.TestCase):
    def setUp(self):
        environment = patch.dict("os.environ", {"OPENROUTER_API_KEY": "test-key"}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        post = patch("harness.llm_client.requests.post")
        self.post = post.start()
        self.addCleanup(post.stop)
        self.response = self.post.return_value
        self.response.ok = True
        self.response.status_code = 200
        self.messages = [{"role": "user", "content": "Inspect the demo."}]
        self.tools = [{"type": "function", "function": {
            "name": "read_file", "parameters": {"type": "object", "properties": {
                "path": {"type": "string"}}, "required": ["path"]}}}]
        self.reply({"role": "assistant", "content": "Done."})

    def reply(self, message, reason="stop"):
        self.data = {"choices": [{"finish_reason": reason, "message": message}]}
        self.response.json.return_value = self.data

    def ask(self, **options):
        return ask_model_with_tools("test/model", self.messages, self.tools, **options)

    def test_request_has_exact_messages_tools_and_existing_http_bounds(self):
        before = copy.deepcopy((self.messages, self.tools))
        self.ask()
        self.post.assert_called_once_with(
            API_URL, headers={"Authorization": "Bearer test-key", "Content-Type": "application/json"},
            json={"model": "test/model", "messages": self.messages, "tools": self.tools,
                  "max_tokens": 6000}, timeout=30,
        )
        self.assertEqual((self.messages, self.tools), before)

    def test_tools_budget_does_not_change_legacy_edit_budgets(self):
        self.reply({"role": "assistant", "content": "print(120)\n"})
        self.ask()
        generate_python_code("test/model", "Print factorial of 5")
        generate_unified_diff("test/model", "Update factorial", "print(1)\n")
        self.assertEqual([call.kwargs["json"]["max_tokens"] for call in self.post.call_args_list],
                         [6000, 3000, 3000])

    def test_regular_response_preserves_complete_assistant_message(self):
        message = {"role": "assistant", "content": " Done.\n", "provider_field": {"value": 1}}
        self.reply(message)
        self.assertEqual(self.ask(), message)

    def test_single_call_with_null_content(self):
        message = {"role": "assistant", "content": None, "tool_calls": [tool_call()]}
        self.reply(message, "tool_calls")
        self.assertEqual(self.ask(), message)

    def test_multiple_calls_preserve_order_and_exact_fields(self):
        calls = [tool_call(" id-α ", " custom_tool ", ' { "path" : "a\\nb.py" }\n'),
                 tool_call("call_2", "apply_diff", '{"diff":"--- a/x.py\\n+++ b/x.py\\n"}')]
        calls[0]["provider_extension"] = {"signature": "unchanged"}
        message = {"role": "assistant", "content": "I will inspect.", "tool_calls": calls,
                   "reasoning_details": [{"type": "reasoning.encrypted", "data": "opaque"}]}
        before = copy.deepcopy(message)
        self.reply(message, "tool_calls")
        self.assertEqual(self.ask(), before)
        self.assertEqual(message, before)

    def test_argument_json_is_not_decoded_validated_or_repaired(self):
        for raw in ('', 'not JSON', '{"path":', '  {"x": 1, "x": 2}  ', '[1,2]'):
            with self.subTest(raw=raw):
                self.reply({"role": "assistant", "content": None,
                            "tool_calls": [tool_call(arguments=raw)]}, "tool_calls")
                self.assertEqual(self.ask()["tool_calls"][0]["function"]["arguments"], raw)

    def test_follow_up_passes_tool_result_and_assistant_fields_without_managing_history(self):
        assistant = {"role": "assistant", "content": None, "tool_calls": [tool_call()]}
        result = {"role": "tool", "tool_call_id": "call_1", "content": '{"content":"source"}'}
        self.messages.extend([assistant, result])
        before = copy.deepcopy(self.messages)
        self.ask()
        self.assertEqual(self.post.call_args.kwargs["json"]["messages"], before)
        self.assertEqual(self.messages, before)

    def test_empty_or_null_tool_calls_allowed_for_final_text(self):
        for calls in ([], None):
            with self.subTest(calls=calls):
                message = {"role": "assistant", "content": "Done.", "tool_calls": calls}
                self.reply(message)
                self.assertEqual(self.ask(), message)

    def test_http_and_embedded_api_errors(self):
        for ok, status in ((False, 429), (True, 200)):
            with self.subTest(status=status):
                self.response.ok = ok
                self.response.status_code = status
                self.response.json.return_value = {"error": {"message": "Request rejected"}}
                with self.assertRaisesRegex(RuntimeError, f"OpenRouter error {status}: Request rejected"):
                    self.ask()

    def test_invalid_json(self):
        self.response.json.side_effect = ValueError("invalid")
        with self.assertRaisesRegex(RuntimeError, "invalid JSON"):
            self.ask()
        self.post.assert_called_once()

    def test_malformed_envelopes(self):
        for data in (None, [], "text", {}, {"choices": []}, {"choices": {}},
                     {"choices": [None]}, {"choices": ["bad"]},
                     {"choices": [{"finish_reason": "stop"}]}):
            with self.subTest(data=data):
                self.response.json.return_value = data
                with self.assertRaises(RuntimeError):
                    self.ask()

    def test_invalid_assistant_message(self):
        for message in (None, [], {}, {"role": "tool", "content": "text"},
                        {"content": "text"}, {"role": "assistant"},
                        {"role": "assistant", "content": 5},
                        {"role": "assistant", "content": None},
                        {"role": "assistant", "content": "  "}):
            with self.subTest(message=message):
                self.reply(message)
                with self.assertRaises(RuntimeError):
                    self.ask()

    def test_invalid_tool_call_shapes(self):
        invalid = ["bad", {}, [None], ["call"], [{}],
                   [dict(tool_call(), type="other")],
                   [dict(tool_call(), function=None)],
                   [dict(tool_call(), function={})],
                   [dict(tool_call(), function={"name": "", "arguments": "{}"})],
                   [dict(tool_call(), function={"name": 1, "arguments": "{}"})],
                   [dict(tool_call(), function={"name": "read_file", "arguments": {}})],
                   [dict(tool_call(), function={"name": "read_file"})]]
        for calls in invalid:
            with self.subTest(calls=calls):
                self.reply({"role": "assistant", "content": None, "tool_calls": calls}, "tool_calls")
                with self.assertRaises(RuntimeError):
                    self.ask()

    def test_missing_empty_invalid_or_duplicate_call_ids(self):
        missing = tool_call()
        del missing["id"]
        for calls in ([missing], [tool_call("")], [tool_call(" ")], [tool_call(None)],
                      [tool_call(12)], [tool_call(), tool_call()]):
            with self.subTest(calls=calls):
                self.reply({"role": "assistant", "content": None, "tool_calls": calls}, "tool_calls")
                with self.assertRaisesRegex(RuntimeError, "IDs"):
                    self.ask()

    def test_truncation_rejected_even_with_valid_calls_and_retains_usage(self):
        self.reply({"role": "assistant", "content": None, "tool_calls": [tool_call()]}, "length")
        self.data["usage"] = {"completion_tokens": 9, "cost": 0}
        metrics = ModelMetrics()
        with self.assertRaisesRegex(RuntimeError, "truncated"):
            self.ask(metrics=metrics)
        self.assertEqual((metrics.calls, metrics.output_tokens, metrics.cost_usd), (1, 9, 0))
        self.post.assert_called_once()

    def test_finish_reason_must_match_message(self):
        for reason in (None, "unknown", "content_filter", "error", "tool_calls"):
            with self.subTest(reason=reason):
                self.reply({"role": "assistant", "content": "Done."}, reason)
                with self.assertRaisesRegex(RuntimeError, "finish_reason"):
                    self.ask()
        self.reply({"role": "assistant", "content": None, "tool_calls": [tool_call()]}, "stop")
        with self.assertRaisesRegex(RuntimeError, "finish_reason=tool_calls"):
            self.ask()

    def test_missing_key_stops_before_http_attempt(self):
        metrics = ModelMetrics()
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(ValueError, "not configured"):
                self.ask(metrics=metrics)
        self.assertEqual(metrics.calls, 0)
        self.post.assert_not_called()

    def test_network_timeout_counts_one_attempt_and_does_not_retry(self):
        self.post.side_effect = requests.Timeout("offline timeout")
        metrics = ModelMetrics(output_tokens=5, response_text="old text")
        with self.assertRaises(requests.Timeout):
            self.ask(metrics=metrics)
        self.assertEqual(metrics.calls, 1)
        self.assertIsNone(metrics.output_tokens)
        self.assertIsNone(metrics.response_text)
        self.post.assert_called_once()

    def test_optional_metrics_share_existing_usage_behavior(self):
        self.data.update(model="test/actual", usage={"completion_tokens": 3, "cost": 0})
        metrics = ModelMetrics()
        self.ask(metrics=metrics)
        self.assertEqual((metrics.calls, metrics.output_tokens, metrics.cost_usd,
                          metrics.response_model), (1, 3, 0, "test/actual"))
        self.assertEqual(self.post.call_args.kwargs["json"]["usage"], {"include": True})


if __name__ == "__main__":
    unittest.main()
