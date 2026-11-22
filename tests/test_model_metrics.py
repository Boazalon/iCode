import unittest
from unittest.mock import patch

with patch("dotenv.load_dotenv"):
    from harness.llm_client import ModelMetrics, ask_model, generate_python_code, generate_unified_diff


class TestModelMetrics(unittest.TestCase):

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
        self.data = {
            "model": "test/fixed", "usage": {"completion_tokens": 17, "cost": 0},
            "choices": [{"finish_reason": "stop", "message": {"content": "print(120)\n"}}],
        }
        self.response.json.return_value = self.data

    def test_optional_metrics_preserve_string_result_and_report_zero_cost(self):
        metrics = ModelMetrics()
        self.assertEqual(ask_model("test/fixed", "request", metrics=metrics), "print(120)\n")
        self.assertEqual(metrics.calls, 1)
        self.assertEqual(metrics.output_tokens, 17)
        self.assertEqual(metrics.cost_usd, 0.0)
        self.assertEqual(metrics.response_model, "test/fixed")
        self.assertEqual(self.post.call_args.kwargs["json"]["usage"], {"include": True})
        self.post.assert_called_once()

    def test_existing_calls_do_not_change_payload_or_return_type(self):
        self.assertEqual(ask_model("test/fixed", "request"), "print(120)\n")
        self.assertNotIn("usage", self.post.call_args.kwargs["json"])

    def test_truncated_reply_keeps_reported_usage_without_retry(self):
        self.data["choices"][0]["finish_reason"] = "length"
        metrics = ModelMetrics()
        with self.assertRaisesRegex(RuntimeError, "truncated"):
            generate_unified_diff("test/fixed", "request", "value = 1\n", metrics=metrics)
        self.assertEqual(metrics.output_tokens, 17)
        self.assertEqual(metrics.cost_usd, 0.0)
        self.assertEqual(metrics.calls, 1)
        self.post.assert_called_once()

    def test_invalid_python_keeps_generation_metrics(self):
        self.data["choices"][0]["message"]["content"] = "```python\nprint(120)\n```"
        metrics = ModelMetrics()
        with self.assertRaisesRegex(ValueError, "invalid Python"):
            generate_python_code("test/fixed", "request", metrics=metrics)
        self.assertEqual(metrics.output_tokens, 17)
        self.assertEqual(metrics.cost_usd, 0.0)
        self.post.assert_called_once()

    def test_missing_or_malformed_usage_is_unavailable_without_failing_generation(self):
        invalid = (None, "unknown", {}, {"completion_tokens": True, "cost": False},
                   {"completion_tokens": -1, "cost": -1},
                   {"completion_tokens": "17", "cost": "0.1"},
                   {"completion_tokens": 1.5, "cost": float("nan")},
                   {"cost": float("inf")}, {"cost": 10 ** 400})
        for usage in invalid:
            with self.subTest(usage=usage):
                self.data["usage"] = usage
                metrics = ModelMetrics()
                self.assertEqual(ask_model("test/fixed", "request", metrics=metrics), "print(120)\n")
                self.assertIsNone(metrics.output_tokens)
                self.assertIsNone(metrics.cost_usd)

    def test_http_error_can_still_report_cost(self):
        self.response.ok = False
        self.response.status_code = 500
        self.data["error"] = {"message": "Generation failed"}
        metrics = ModelMetrics()
        with self.assertRaisesRegex(RuntimeError, "Generation failed"):
            ask_model("test/fixed", "request", metrics=metrics)
        self.assertEqual(metrics.calls, 1)
        self.assertEqual(metrics.output_tokens, 17)

    def test_network_failure_does_not_reuse_old_measurements(self):
        self.post.side_effect = ConnectionError("Unavailable")
        metrics = ModelMetrics(output_tokens=17, cost_usd=0.1, response_model="old/model")
        with self.assertRaises(ConnectionError):
            ask_model("test/fixed", "request", metrics=metrics)
        self.assertEqual(metrics.calls, 1)
        self.assertIsNone(metrics.output_tokens)
        self.assertIsNone(metrics.cost_usd)
        self.assertIsNone(metrics.response_model)

    def test_missing_key_does_not_count_as_a_model_call(self):
        metrics = ModelMetrics()
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(ValueError, "not configured"):
                ask_model("test/fixed", "request", metrics=metrics)
        self.assertEqual(metrics.calls, 0)
        self.post.assert_not_called()

    def test_response_text_is_retained_exactly_before_truncation_is_rejected(self):
        raw = "```diff\r\n+test-key\r\n```"
        self.data["choices"][0] = {"finish_reason": "length", "message": {"content": raw}}
        metrics = ModelMetrics()

        with self.assertRaisesRegex(RuntimeError, "truncated"):
            generate_unified_diff("test/fixed", "request", "value = 1", metrics=metrics)

        self.assertEqual(metrics.response_text, raw)
        self.assertNotIn(raw, repr(metrics))
        self.post.assert_called_once()

    def test_network_failure_clears_a_previous_response(self):
        self.post.side_effect = ConnectionError("Unavailable")
        metrics = ModelMetrics(response_text="old response")
        with self.assertRaises(ConnectionError):
            ask_model("test/fixed", "request", metrics=metrics)
        self.assertIsNone(metrics.response_text)


if __name__ == "__main__":
    unittest.main()
