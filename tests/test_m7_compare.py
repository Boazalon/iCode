"""Mocked M7 observation; never execute demo code or call a service."""

from contextlib import redirect_stdout
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import requests

with patch("dotenv.load_dotenv"):
    from experiments import m7_compare as experiment
    from harness.llm_client import ModelMetrics, ask_model_with_tools, OpenRouterAPIError, OpenRouterProtocolError


def response(*, usage=None, status=200, calls=None, error=False, finish=None):
    message = {"role": "assistant", "content": "private response sentinel"}
    if calls:
        message["tool_calls"] = calls
    body = {"model": "deepseek/deepseek-v3.2", "provider": "ExampleProvider", "id": "gen-example",
            "choices": [{"finish_reason": finish or ("tool_calls" if calls else "stop"), "message": message}]}
    if usage is not None:
        body["usage"] = usage
    if error:
        body["error"] = {"code": 503, "message": "private error sentinel sk-do-not-log-this"}
    result = Mock(ok=status < 400, status_code=status)
    result.json.return_value = body
    return result


class TestMeasurements(unittest.TestCase):
    def setUp(self):
        environment = patch.dict("os.environ", {"OPENROUTER_API_KEY": "fake-test-key"}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        http = patch("requests.post")
        self.post = http.start()
        self.addCleanup(http.stop)
        self.metrics = experiment.ObservedMetrics()
        self.measurements = experiment.Measurements()

    def call(self):
        return self.measurements.observe(ask_model_with_tools, "test/model", [], [], metrics=self.metrics)

    def test_success_and_decimal_sum_of_captured_values(self):
        self.post.side_effect = [response(usage={"prompt_tokens": 8, "completion_tokens": 2, "cost": 0.1}),
                                 response(usage={"prompt_tokens": 10, "completion_tokens": 3, "cost": 0.2})]
        self.call()
        self.call()
        report = self.measurements.summary()
        self.assertEqual(report["observed_calls"], 2)
        self.assertEqual(report["totals"]["cost_usd"]["total"], "0.3")
        self.assertEqual(report["totals"]["prompt_tokens"]["total"], 18)
        self.assertEqual(report["totals"]["completion_tokens"]["total"], 5)
        self.assertEqual(self.post.call_count, 2)

    def test_api_error_with_usage_is_counted_once_and_exception_preserved(self):
        self.post.return_value = response(usage={"completion_tokens": 7, "cost": 0.4}, status=503, error=True)
        with self.assertRaises(OpenRouterAPIError):
            self.call()
        row, = self.measurements.rows
        self.assertEqual((row["attempt"], row["outcome"], row["cost_usd"], row["provider_error_code"]),
                         (1, "api_error", "0.4", 503))
        self.assertNotIn("private", json.dumps(self.measurements.summary()) + json.dumps(row))
        self.post.assert_called_once()

    def test_protocol_error_preserves_reported_cost_without_retry(self):
        self.post.return_value = response(usage={"cost": 0.01}, finish="length")
        with self.assertRaises(OpenRouterProtocolError):
            self.call()
        self.assertEqual(self.measurements.rows[0]["outcome"], "protocol_error")
        self.assertEqual(self.measurements.summary()["totals"]["cost_usd"]["total"], "0.01")
        self.post.assert_called_once()

    def test_success_then_timeout_does_not_reuse_usage_or_identity(self):
        self.post.side_effect = [response(usage={"prompt_tokens": 9, "completion_tokens": 3, "cost": 0}), requests.Timeout()]
        self.call()
        with self.assertRaises(requests.Timeout):
            self.call()
        first, second = self.measurements.rows
        self.assertEqual(first["cost_usd"], "0.0")
        for key in ("prompt_tokens", "completion_tokens", "cost_usd", "provider", "generation_id", "response_model"):
            self.assertIsNone(second[key])
        self.assertEqual(second["outcome"], "timeout")
        self.assertEqual(self.measurements.summary()["totals"]["cost_usd"],
                         {"total": "unavailable", "known_subtotal": "0.0", "reported_attempts": 1, "attempts": 2})

    def test_zero_is_known_missing_is_unknown_independently_for_each_metric(self):
        self.post.side_effect = [response(usage={"cost": 0}), response(usage={"prompt_tokens": 6})]
        self.call()
        self.call()
        totals = self.measurements.summary()["totals"]
        self.assertEqual(totals["cost_usd"]["reported_attempts"], 1)
        self.assertEqual(totals["prompt_tokens"]["known_subtotal"], 6)
        self.assertEqual(totals["completion_tokens"]["total"], "unavailable")

    def test_invalid_metrics_remain_unavailable(self):
        for cost in (True, -1, "0.2", float("nan"), float("inf")):
            with self.subTest(cost=cost):
                self.post.return_value = response(usage={"cost": cost})
                self.call()
                self.assertIsNone(self.measurements.rows[-1]["cost_usd"])

    def test_missing_key_counts_zero_and_does_not_copy_previous_values(self):
        self.post.return_value = response(usage={"cost": 0.25})
        self.call()
        with patch.dict("os.environ", {}, clear=True), self.assertRaises(ValueError):
            self.call()
        self.assertEqual(len(self.measurements.rows), 1)
        self.assertEqual(self.metrics.calls, 1)
        self.assertEqual(self.measurements.preflight_outcomes, ["preflight_error"])
        self.post.assert_called_once()

    def test_duplicate_observation_is_not_added_to_totals(self):
        self.post.return_value = response(usage={"cost": 0.1})
        self.call()
        self.measurements.record_attempt(0, self.metrics, "success", 1)
        self.assertEqual(self.measurements.summary()["observed_calls"], 1)
        self.assertEqual(self.measurements.summary()["totals"]["cost_usd"]["total"], "0.1")
        self.assertIn("duplicate_observation", self.measurements.errors)

    def test_observer_forwards_original_arguments_return_and_payload(self):
        self.post.return_value = response(usage={"cost": 0})
        messages = [{"role": "user", "content": "private prompt sentinel"}]
        direct = ask_model_with_tools("test/model", messages, [], metrics=ModelMetrics())
        expected = copy.deepcopy(self.post.call_args.kwargs)
        observed = self.measurements.observe(ask_model_with_tools, "test/model", messages, [], metrics=self.metrics)
        self.assertEqual(direct, observed)
        self.assertEqual(self.post.call_args.kwargs, expected)
        serialized = json.dumps(self.measurements.rows)
        self.assertNotIn("private", serialized)
        self.assertNotIn("fake-test-key", serialized)

    def test_journal_failure_does_not_change_success_or_repeat_request(self):
        with tempfile.TemporaryDirectory() as directory:
            self.measurements.journal = Path(directory)  # Cannot append to a directory.
            self.post.return_value = response(usage={"cost": 0})
            self.assertEqual(self.call()["role"], "assistant")
        self.assertIn("journal_write_failed", self.measurements.errors)
        self.post.assert_called_once()

    def test_timing_is_monotonic_elapsed_and_no_sensitive_labels(self):
        self.measurements.clock = iter([10.0, 12.5]).__next__
        self.post.return_value = response(usage={"cost": 0})
        self.post.return_value.json.return_value["provider"] = "sk-do-not-log-this"
        self.call()
        self.assertEqual(self.measurements.summary()["api_seconds"], 2.5)
        self.assertIsNone(self.measurements.rows[0]["provider"])

    def test_interrupt_keeps_attempt_without_swallowing_interrupt(self):
        self.post.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.call()
        self.assertEqual((self.metrics.calls, self.measurements.rows[0]["outcome"]), (1, "user_interrupted"))


class TestComparisonLauncher(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.run = self.root / "trial"
        self.run.mkdir()
        (self.run / "results").mkdir()
        (self.run / "experiment.json").write_text("{}\n")
        experiment.write_json(self.run / "preflight.json", {
            "ready": True, "definition_sha256": experiment.sha256(self.run / "experiment.json")})
        (self.run / "request.txt").write_text("Frozen request only.\n")
        for key in experiment.MODELS:
            workspace = self.run / "workspaces" / key
            (workspace / "tests").mkdir(parents=True)
            (workspace / "calculator.py").write_text("value = 1\n")
            (workspace / "factorial.py").write_text("value = 2\n")
        (self.run / "held_out").mkdir()
        (self.run / "held_out/test_acceptance.py").write_text("# hidden input sentinel\n")
        for target, value in (("experiments.m7_compare.ROOT", self.root), ("experiments.m7_compare.RUN", self.run)):
            replacement = patch(target, value)
            replacement.start()
            self.addCleanup(replacement.stop)
        env = patch.dict("os.environ", {"OPENROUTER_API_KEY": "fake-test-key"}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def launch(self, replies):
        with patch.object(experiment, "check_ready"), patch.object(experiment, "verify_model_artifacts"), \
             patch("requests.post", side_effect=replies) as post, redirect_stdout(io.StringIO()):
            experiment.run_trial("deepseek")
        return json.loads((self.run / "results/deepseek/result.json").read_text()), post

    def test_existing_cli_loop_and_trace_reconcile_without_hidden_prompt_or_extra_calls(self):
        tool = {"id": "list_1", "type": "function", "function": {"name": "list_files", "arguments": "{}"}}
        original_ask, original_metrics, original_loop = experiment.tool_loop.ask_model_with_tools, experiment.tool_loop.ModelMetrics, experiment.cli.run_tool_loop
        report, post = self.launch([response(calls=[tool], usage={"prompt_tokens": 10, "completion_tokens": 3, "cost": 0.1}),
                                    response(usage={"prompt_tokens": 20, "completion_tokens": 2, "cost": 0.2})])
        self.assertEqual((report["model_calls"], report["stop_reason"]), (2, "model_finished"))
        self.assertTrue(report["calls_match"])
        self.assertTrue(report["trace_tokens_match"])
        self.assertEqual(report["totals"]["cost_usd"]["total"], "0.3")
        self.assertEqual(post.call_count, 2)
        sent = [call.kwargs["json"] for call in post.call_args_list]
        self.assertEqual(sent[0]["messages"][1]["content"], "Frozen request only.")
        self.assertNotIn("hidden input sentinel", json.dumps(sent))
        self.assertNotIn("hidden input sentinel", json.dumps(report))
        self.assertIs(experiment.tool_loop.ask_model_with_tools, original_ask)
        self.assertIs(experiment.tool_loop.ModelMetrics, original_metrics)
        self.assertIs(experiment.cli.run_tool_loop, original_loop)
        with self.assertRaises(FileExistsError), patch.object(experiment, "check_ready"), patch.object(experiment, "verify_model_artifacts"):
            experiment.run_trial("deepseek")

    def test_failed_trial_retains_cost_and_zero_retries(self):
        report, post = self.launch([response(usage={"cost": 0.01}, status=503, error=True)])
        self.assertEqual((report["model_calls"], report["stop_reason"]), (1, "api_error"))
        self.assertEqual(report["totals"]["cost_usd"]["total"], "0.01")
        self.assertTrue(report["completed"])
        post.assert_called_once()

    def test_evaluation_refuses_before_both_trials_finish_without_docker(self):
        with patch.object(experiment, "run_demo_tests") as docker, self.assertRaises(FileNotFoundError):
            experiment.evaluate()
        docker.assert_not_called()

    def test_evaluation_is_separate_and_reports_acceptance_even_with_visible_failures(self):
        from harness.docker_test_runner import DockerTestResult
        from harness.test_integrity import TestBaseline
        from harness.workspace import Workspace

        expected = experiment.inventory(self.run / "workspaces/deepseek")
        config = {"baseline_files_sha256": expected,
                  "acceptance_sha256": experiment.sha256(self.run / "held_out/test_acceptance.py"),
                  "tests_digest": TestBaseline.capture(Workspace(str(self.run / "workspaces/deepseek"))).digest}
        (self.run / "experiment.json").write_text(json.dumps(config))
        for key in experiment.MODELS:
            destination = self.run / "results" / key
            destination.mkdir()
            experiment.write_json(destination / "result.json", {
                "completed": True, "final_files_sha256": expected,
                "totals": {key: {"total": "unavailable"} for key in ("prompt_tokens", "completion_tokens", "cost_usd")}})
        seen = []

        def fake_runner(workspace, **kwargs):
            held_out = (workspace.root / "tests/test_acceptance.py").exists()
            seen.append(held_out)
            if held_out:
                self.assertFalse(workspace.root.is_relative_to(self.run))
            return DockerTestResult(status="failed", exit_code=1,
                                    report={"tests": [{"id": experiment.ACCEPTANCE_ID, "outcome": "passed"}]})

        with patch.object(experiment, "run_demo_tests", side_effect=fake_runner), redirect_stdout(io.StringIO()):
            experiment.evaluate()
        self.assertEqual(seen, [False, True, False, True])
        evaluated = json.loads((self.run / "evaluation.json").read_text())
        for key in experiment.MODELS:
            self.assertEqual(experiment.inventory(self.run / "workspaces" / key), expected)
            self.assertTrue(evaluated[key]["sources_preserved"])
            self.assertEqual(evaluated[key]["acceptance"], "passed")

    def test_inventory_rejects_symlinks_and_distinguishes_bytes(self):
        folder = self.run / "workspaces/deepseek"
        initial = experiment.inventory(folder)
        (folder / "calculator.py").write_bytes(b"value = 1")
        self.assertNotEqual(initial, experiment.inventory(folder))
        (folder / "link.py").symlink_to(folder / "calculator.py")
        with self.assertRaises(ValueError):
            experiment.inventory(folder)


if __name__ == "__main__":
    unittest.main()
