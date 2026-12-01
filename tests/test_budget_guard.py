"""Real JSON decoding with mocked HTTP/Docker; no generated code runs on host."""

from contextlib import redirect_stdout
from decimal import Decimal, localcontext
from dataclasses import asdict
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import requests

with patch("dotenv.load_dotenv"):
    from harness.cli import main, _positive_cost
    from harness.llm_client import ModelMetrics, ask_model_with_tools
    from harness.tool_loop import run_tool_loop

from harness.budget import BudgetGuard
from harness.tracing import RESPAN_URL, RunTrace
from harness.workspace import Workspace
from runner_fixtures import passed_test_run
from test_tool_loop import BEFORE, AFTER, assistant, call, patch_call


def reply(cost=None, *, message=None, status=200, error=False, finish=None):
    """Cost is a JSON lexeme, not an already rounded Python float."""
    message = message if message is not None else assistant(call())
    body = {"model": "test/model", "usage": {"prompt_tokens": 8, "completion_tokens": 3},
            "choices": [{"finish_reason": finish or ("tool_calls" if message.get("tool_calls") else "stop"),
                         "message": message}]}
    if cost is not None:
        body["usage"]["cost"] = "__COST_LEXEME__"
    if error:
        body["error"] = {"message": "private provider error sentinel"}
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(body).replace('"__COST_LEXEME__"', cost or "null").encode()
    response.json = Mock(wraps=response.json)
    return response


class BudgetFixture:
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        (self.root / "tests").mkdir()
        (self.root / "factorial.py").write_bytes(BEFORE)
        self.workspace = Workspace(str(self.root))
        env = patch.dict("os.environ", {"OPENROUTER_API_KEY": "router-fake-secret"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        http = patch("requests.post")
        self.post = http.start()
        self.addCleanup(http.stop)
        runner = patch("harness.tools.run_demo_tests", side_effect=passed_test_run)
        self.runner = runner.start()
        self.addCleanup(runner.stop)
        approval = patch("builtins.input", return_value="yes")
        self.approval = approval.start()
        self.addCleanup(approval.stop)
        output = patch("sys.stdout", io.StringIO())
        output.start()
        self.addCleanup(output.stop)

    def run_loop(self, budget="0.1", limit=5, trace=None):
        return run_tool_loop("test/model", "Update the fixture.", self.workspace,
                             max_cost_usd=Decimal(budget) if budget is not None else None,
                             max_model_calls=limit, trace=trace)


class TestBudgetGuard(BudgetFixture, unittest.TestCase):
    def test_exact_threshold_blocks_next_request_after_approved_patch_and_tests(self):
        self.post.side_effect = [reply("0.04"), reply("0.06", message=assistant(patch_call()))]
        result = self.run_loop()
        self.assertEqual((result.stop_reason, result.model_calls), ("budget_limit", 2))
        self.assertEqual(result.accumulated_cost_usd, Decimal("0.10"))
        self.assertEqual(result.cost_accounted_calls, 2)
        self.assertTrue(result.cost_complete)
        self.assertFalse(result.budget_overrun)
        self.assertTrue(result.patch_applied)
        self.assertEqual(result.verification_status, "passed")
        self.assertEqual((self.root / "factorial.py").read_bytes(), AFTER)
        self.assertEqual(json.loads(result.messages[-1]["content"])["tests"]["status"], "passed")
        self.assertEqual(self.post.call_count, 2)
        self.runner.assert_called_once()
        self.approval.assert_called_once()

    def test_overrun_is_exact_and_last_tool_batch_is_retained(self):
        self.post.return_value = reply("0.12")
        result = self.run_loop()
        self.assertEqual(result.stop_reason, "budget_limit")
        self.assertEqual(result.accumulated_cost_usd, Decimal("0.12"))
        self.assertEqual(result.overrun_usd, Decimal("0.02"))
        self.assertTrue(result.budget_overrun)
        self.assertEqual(result.messages[-1]["role"], "tool")
        self.post.assert_called_once()

    def test_reported_zero_allows_continuation_and_is_complete(self):
        self.post.side_effect = [reply("0"), reply("0.0"), reply("0", message=assistant())]
        result = self.run_loop()
        self.assertEqual((result.stop_reason, result.model_calls), ("model_finished", 3))
        self.assertEqual(result.accumulated_cost_usd, Decimal(0))
        self.assertEqual(result.cost_accounted_calls, 3)
        self.assertTrue(result.cost_complete)

    def test_missing_cost_after_known_cost_keeps_partial_subtotal(self):
        self.post.side_effect = [reply("0.04"), reply()]
        result = self.run_loop()
        self.assertEqual((result.stop_reason, result.model_calls), ("cost_unavailable", 2))
        self.assertEqual(result.accumulated_cost_usd, Decimal("0.04"))
        self.assertEqual(result.cost_accounted_calls, 1)
        self.assertFalse(result.cost_complete)
        self.assertIsNone(result.budget_overrun)
        self.assertIsNone(result.overrun_usd)
        self.assertEqual(self.post.call_count, 2)

    def test_invalid_costs_block_continuation_without_becoming_zero(self):
        for lexeme in (None, "null", "true", "false", '"0.01"', "-0.01", "NaN", "Infinity", "-Infinity"):
            with self.subTest(cost=lexeme):
                self.post.reset_mock()
                self.post.return_value = reply(lexeme)
                result = self.run_loop()
                self.assertEqual((result.stop_reason, result.model_calls), ("cost_unavailable", 1))
                self.assertEqual(result.cost_accounted_calls, 0)
                self.assertFalse(result.cost_complete)
                self.post.assert_called_once()

    def test_api_error_preserves_reason_and_captures_cost_before_validation(self):
        self.post.return_value = reply("0.12", status=503, error=True)
        result = self.run_loop()
        self.assertEqual((result.stop_reason, result.model_calls), ("api_error", 1))
        self.assertEqual(result.accumulated_cost_usd, Decimal("0.12"))
        self.assertTrue(result.cost_complete)
        self.assertTrue(result.budget_overrun)
        self.post.assert_called_once()

    def test_protocol_error_preserves_reason_and_reported_cost(self):
        self.post.return_value = reply("0.12", finish="length")
        result = self.run_loop()
        self.assertEqual(result.stop_reason, "protocol_error")
        self.assertEqual(result.accumulated_cost_usd, Decimal("0.12"))
        self.assertEqual(result.cost_accounted_calls, 1)
        self.assertEqual(len(result.messages), 2)

    def test_failed_attempt_missing_cost_preserves_api_error_and_marks_incomplete(self):
        self.post.return_value = reply(status=503, error=True)
        result = self.run_loop()
        self.assertEqual(result.stop_reason, "api_error")
        self.assertFalse(result.cost_complete)
        self.assertEqual(result.cost_accounted_calls, 0)

    def test_timeout_does_not_reuse_cost_from_previous_attempt(self):
        self.post.side_effect = [reply("0.01"), requests.Timeout("private timeout sentinel")]
        result = self.run_loop()
        self.assertEqual((result.stop_reason, result.model_calls), ("api_error", 2))
        self.assertEqual(result.accumulated_cost_usd, Decimal("0.01"))
        self.assertFalse(result.cost_complete)
        self.assertEqual(result.cost_accounted_calls, 1)

    def test_preflight_failure_counts_no_attempt_or_missing_cost(self):
        with patch.dict("os.environ", {}, clear=True):
            result = self.run_loop()
        self.assertEqual((result.stop_reason, result.model_calls), ("api_error", 0))
        self.assertTrue(result.cost_complete)
        self.assertEqual(result.cost_accounted_calls, 0)
        self.post.assert_not_called()

    def test_limit_precedence_for_a_batch_on_last_permitted_call(self):
        for cost, expected in (("0.01", "call_limit"), ("0.1", "budget_limit"), (None, "cost_unavailable")):
            with self.subTest(cost=cost):
                self.post.return_value = reply(cost)
                result = self.run_loop(limit=1)
                self.assertEqual((result.stop_reason, result.model_calls), (expected, 1))

    def test_natural_completion_precedes_budget_and_unknown_cost_stops(self):
        for cost in ("0.1", "0.12", None):
            with self.subTest(cost=cost):
                self.post.return_value = reply(cost, message=assistant())
                result = self.run_loop(limit=1)
                self.assertEqual((result.stop_reason, result.model_calls), ("model_finished", 1))
                self.assertEqual(result.cost_complete, cost is not None)

    def test_test_integrity_has_priority_over_budget_limit(self):
        self.post.return_value = reply("0.1")
        def change_tests(*args):
            (self.root / "tests/test_unexpected.py").write_text("# authored fixture\n")
            return {"status": "success"}
        with patch("harness.tool_loop.WorkspaceTools.execute", side_effect=change_tests):
            result = self.run_loop()
        self.assertEqual(result.stop_reason, "test_integrity_error")
        self.assertEqual(result.accumulated_cost_usd, Decimal("0.1"))

    def test_interruption_keeps_original_reason_and_known_cost(self):
        self.post.side_effect = [reply("0.01"), KeyboardInterrupt()]
        result = self.run_loop()
        self.assertEqual(result.stop_reason, "user_interrupted")
        self.assertEqual(result.accumulated_cost_usd, Decimal("0.01"))
        self.assertFalse(result.cost_complete)

    def test_multiple_tools_in_one_response_do_not_count_cost_twice(self):
        self.post.return_value = reply("0.02", message=assistant(call(), call("list_1", "list_files", {})))
        result = self.run_loop(limit=1)
        self.assertEqual(result.accumulated_cost_usd, Decimal("0.02"))
        self.assertEqual(result.cost_accounted_calls, 1)
        self.assertEqual(len([m for m in result.messages if m["role"] == "tool"]), 2)

    def test_original_json_precision_and_zero_addition_are_preserved(self):
        cost = "0.99999999999999999999999999999"
        self.post.side_effect = [reply(cost), reply("0"), reply("0", message=assistant())]
        with localcontext() as context:
            context.prec = 6
            result = self.run_loop(budget="1")
        self.assertEqual(result.model_calls, 3)
        self.assertEqual(result.accumulated_cost_usd, Decimal(cost))

    def test_exact_addition_over_default_decimal_precision_reaches_threshold(self):
        self.post.side_effect = [reply("0.99999999999999999999999999999"), reply("1e-29")]
        result = self.run_loop(budget="1")
        self.assertEqual((result.stop_reason, result.model_calls), ("budget_limit", 2))
        self.assertEqual(result.accumulated_cost_usd, Decimal(1))

    def test_pathological_exponent_gap_is_unavailable_without_rounding(self):
        self.post.side_effect = [reply("1"), reply("1e-10000000")]
        result = self.run_loop(budget="2")
        self.assertEqual((result.stop_reason, result.model_calls), ("cost_unavailable", 2))
        self.assertEqual(result.accumulated_cost_usd, Decimal(1))
        self.assertFalse(result.cost_complete)

    def test_provider_extension_numbers_keep_legacy_json_serialization(self):
        message = assistant(call())
        message["provider_extension"] = {"number": 0.123, "nested": [0.456]}
        sent = []
        replies = iter([reply("0.01", message=message), reply("0", message=assistant())])
        def respond(*args, **kwargs):
            sent.append(json.loads(json.dumps(kwargs["json"], allow_nan=False)))
            return next(replies)
        self.post.side_effect = respond
        result = self.run_loop()
        self.assertEqual(result.stop_reason, "model_finished")
        self.assertEqual(sent[1]["messages"][2]["provider_extension"], message["provider_extension"])

    def test_disabled_guard_keeps_single_decode_and_no_cost_stop(self):
        first, last = reply(), reply(message=assistant())
        self.post.side_effect = [first, last]
        result = self.run_loop(budget=None)
        self.assertEqual((result.stop_reason, result.model_calls), ("model_finished", 2))
        first.json.assert_called_once_with()
        last.json.assert_called_once_with()
        self.assertIsNone(result.max_cost_usd)
        self.assertIsNone(result.accumulated_cost_usd)
        self.assertIsNone(result.cost_complete)
        json.dumps(asdict(result), allow_nan=False)

    def test_nonpositive_nonfinite_or_nondecimal_programmatic_budget_is_rejected(self):
        for value in (Decimal(0), Decimal(-1), Decimal("NaN"), Decimal("Infinity"), True, 0.1, "0.1"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                run_tool_loop("test/model", "request", self.workspace, max_cost_usd=value)
        self.post.assert_not_called()

    def test_repeated_attempt_id_is_not_accounted_twice(self):
        guard = BudgetGuard(Decimal(1))
        guard.record(1, Decimal("0.2"))
        guard.record(1, Decimal("0.2"))
        guard.record(1, None)
        self.assertEqual(guard.total, Decimal("0.2"))
        self.assertEqual(guard.accounted_calls, 1)
        self.assertTrue(guard.complete)

    def test_bounded_addition_accepts_full_supported_coefficient_width(self):
        guard = BudgetGuard(Decimal("1e4096"))
        guard.record(1, Decimal("1e4095"))
        guard.record(2, Decimal(1))
        self.assertTrue(guard.complete)
        self.assertEqual(guard.total, Decimal("1" + "0" * 4094 + "1"))

    def test_partial_aggregate_can_still_prove_overrun_without_exact_amount(self):
        self.post.side_effect = [reply("1"), reply("1e10000000")]
        result = self.run_loop(budget="2")
        self.assertEqual(result.stop_reason, "cost_unavailable")
        self.assertTrue(result.budget_overrun)
        self.assertIsNone(result.overrun_usd)

    def test_cost_equal_to_budget_plus_known_positive_subtotal_proves_overrun(self):
        guard = BudgetGuard(Decimal(1))
        guard.record(1, Decimal("1e-10000"))
        guard.record(2, Decimal(1))
        self.assertEqual(guard.stop_reason, "cost_unavailable")
        self.assertTrue(guard.snapshot()["budget_overrun"])
        self.assertIsNone(guard.snapshot()["overrun_usd"])

    def test_opt_in_exact_metrics_keep_legacy_float_field(self):
        response = reply("0.12345678901234567890123456789", message=assistant())
        self.post.return_value = response
        metrics = ModelMetrics(capture_exact_cost=True)
        ask_model_with_tools("test/model", [], [], metrics=metrics)
        self.assertEqual(metrics.exact_cost_usd, Decimal("0.12345678901234567890123456789"))
        self.assertIs(type(metrics.cost_usd), float)
        self.assertEqual(response.json.call_count, 2)
        self.assertEqual(response.json.call_args.kwargs, {"parse_float": Decimal})
        self.post.assert_called_once()


class TestBudgetCLI(BudgetFixture, unittest.TestCase):
    def cli(self, value, *, mode="tools"):
        args = ["icode", "--model", "test/model", "--workspace", str(self.root),
                "--mode", mode, "--max-cost-usd=" + value]
        output = io.StringIO()
        with patch("sys.argv", args), patch("builtins.input", return_value="fixture request"), redirect_stdout(output):
            main()
        return output.getvalue()

    def test_cli_prints_budget_exact_cost_overrun_and_coverage(self):
        self.post.return_value = reply("0.12")
        output = self.cli("0.1")
        for text in ("Budget USD: 0.1", "Reported cost USD: 0.12", "Budget overrun USD: 0.02",
                     "Cost coverage: 1/1", "Stop reason: budget_limit", "not a hard billing cap"):
            self.assertIn(text, output)

    def test_cli_marks_missing_cost_as_partial(self):
        self.post.return_value = reply()
        output = self.cli("0.1")
        self.assertIn("known subtotal; incomplete", output)
        self.assertIn("Cost coverage: 0/1", output)
        self.assertIn("Budget overrun USD: unavailable", output)

    def test_cli_rejects_invalid_budgets_before_prompt_or_http(self):
        for value in ("0", "-1", "NaN", "sNaN", "Infinity", "-Infinity", "invalid"):
            with self.subTest(value=value), patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as error:
                self.cli(value)
            self.assertEqual(error.exception.code, 2)
        self.post.assert_not_called()

    def test_cli_rejects_budget_in_legacy_modes(self):
        for mode in ("whole-file", "diff"):
            with self.subTest(mode=mode), patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as error:
                self.cli("0.1", mode=mode)
            self.assertEqual(error.exception.code, 2)
        self.post.assert_not_called()

    def test_small_positive_finite_cli_budget_is_not_rounded_to_zero(self):
        self.assertEqual(_positive_cost("1e-10000000"), Decimal("1e-10000000"))


class TestBudgetTracing(BudgetFixture, unittest.TestCase):
    def trace_run(self, response, *, fail_export=False):
        self.uploads = []
        def respond(url, **kwargs):
            if url != RESPAN_URL:
                return response
            self.uploads.append(json.loads(json.dumps(kwargs["json"], allow_nan=False)))
            if fail_export:
                raise requests.Timeout("private export error sentinel")
            result = Mock(status_code=201)
            result.json.return_value = {"success_count": len(kwargs["json"]["logs"]), "error_count": 0, "errors": []}
            return result
        self.post.side_effect = respond
        with patch.dict("os.environ", {"RESPAN_API_KEY": "respan-fake-secret"}):
            return self.run_loop()

    def test_reported_and_accumulated_cost_are_exact_allowlisted_metadata(self):
        value = "0.12345678901234567890123456789"
        result = self.trace_run(reply(value))
        rows = self.uploads[0]["logs"]
        root = rows[0]
        model = next(row for row in rows if row["log_type"] == "chat")
        self.assertEqual(root["metadata"]["outcome"], "budget_limit")
        self.assertEqual(root["metadata"]["accumulated_cost_usd"], value)
        self.assertEqual(root["metadata"]["overrun_usd"], "0.02345678901234567890123456789")
        self.assertEqual(model["metadata"]["reported_cost_usd"], value)
        self.assertEqual(model["metadata"]["cost_accounted_calls"], 1)
        self.assertTrue(root["metadata"]["cost_complete"])
        self.assertEqual(result.tracing.status, "accepted")
        self.assertNotIn("router-fake-secret", json.dumps(rows))
        self.assertNotIn("Update the fixture.", json.dumps(rows))

    def test_missing_cost_export_is_explicitly_incomplete(self):
        self.trace_run(reply())
        rows = self.uploads[0]["logs"]
        root = rows[0]
        model = next(row for row in rows if row["log_type"] == "chat")
        self.assertEqual(root["metadata"]["outcome"], "cost_unavailable")
        self.assertFalse(root["metadata"]["cost_complete"])
        self.assertEqual(root["metadata"]["cost_attempts"], 1)
        self.assertEqual(root["metadata"]["cost_accounted_calls"], 0)
        self.assertIsNone(root["metadata"]["budget_overrun"])
        self.assertIsNone(model["metadata"]["reported_cost_usd"])

    def test_export_failure_cannot_trigger_more_model_calls(self):
        result = self.trace_run(reply("0.12"), fail_export=True)
        self.assertEqual((result.stop_reason, result.model_calls), ("budget_limit", 1))
        self.assertEqual(result.accumulated_cost_usd, Decimal("0.12"))
        self.assertEqual(result.tracing.code, "timeout")
        self.assertEqual(self.post.call_count, 2)  # One model request, one trace export.

    def test_cost_projection_ignores_untrusted_types_and_arbitrary_fields(self):
        trace = RunTrace("test/model", 1)
        trace.record({"event": "budget", "round": 0, "max_cost_usd": "router-fake-secret",
                      "reported_cost_usd": Decimal("NaN"), "accumulated_cost_usd": -1,
                      "cost_complete": "private sentinel", "cost_attempts": True,
                      "headers": {"Authorization": "router-fake-secret"}})
        self.assertEqual(trace.logs[0]["metadata"], {})


if __name__ == "__main__":
    unittest.main()
