import difflib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

with patch("dotenv.load_dotenv"):
    from experiments import compare_edits as experiment

from harness.workspace import Workspace


BASELINE = b"value = 1\nprint(value)\n"
UPDATED = b"value = 2\nprint(value)\n"
DIFF = "".join(difflib.unified_diff(
    BASELINE.decode().splitlines(keepends=True), UPDATED.decode().splitlines(keepends=True),
    fromfile="a/factorial.py", tofile="b/factorial.py",
))


def response(content, tokens=17, model="test/fixed", reason="stop"):
    result = Mock(ok=True, status_code=200)
    result.json.return_value = {
        "model": model, "usage": {"completion_tokens": tokens, "cost": 0},
        "choices": [{"finish_reason": reason, "message": {"content": content}}],
    }
    return result


class TestEditComparison(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.source = self.root / "demo"
        self.source.mkdir()
        self.original = self.source / "factorial.py"
        self.original.write_bytes(BASELINE)
        self.results = self.root / "results"
        environment = patch.dict("os.environ", {"OPENROUTER_API_KEY": "test-key"}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        post = patch("harness.llm_client.requests.post")
        self.post = post.start()
        self.addCleanup(post.stop)
        self.post.side_effect = lambda *a, **kw: response(
            DIFF if "Return only a unified diff" in kw["json"]["messages"][-1]["content"]
            else UPDATED.decode()
        )
        setup = patch.object(experiment, "preflight")
        self.preflight = setup.start()
        self.addCleanup(setup.stop)
        behavior = patch.object(experiment, "run_behavior_tests", return_value={"status": "passed", "checks": []})
        self.behavior = behavior.start()
        self.addCleanup(behavior.stop)
        approval = patch("builtins.input", return_value="y")
        self.approval = approval.start()
        self.addCleanup(approval.stop)
        printer = patch("builtins.print")
        self.output = printer.start()
        self.addCleanup(printer.stop)

    def run_comparison(self, model="test/fixed", *, scenario="help"):
        return experiment.run_comparison(model, Workspace(str(self.source)), self.results,
                                         scenario=scenario)

    def tearDown(self):
        self.assertEqual(self.original.read_bytes(), BASELINE)

    def test_same_baseline_request_model_and_checks_with_one_call_per_format(self):
        seen = []

        def respond(*args, **kwargs):
            run = next(self.results.iterdir())
            if not seen:
                for mode in ("whole-file", "diff"):
                    self.assertEqual((run / mode / "factorial.py").read_bytes(), BASELINE)
            payload = kwargs["json"]
            prompt = payload["messages"][-1]["content"]
            self.assertIn(BASELINE.decode(), prompt)
            if "Return only a unified diff" in prompt:
                self.assertTrue(prompt.endswith(
                    "Developer request:\nBEGIN REQUEST\n" + experiment.REQUEST + "\nEND REQUEST"
                ))
            else:
                self.assertTrue(prompt.endswith("Developer request:\n" + experiment.REQUEST))
            self.assertEqual(payload["model"], "test/fixed")
            self.assertEqual(payload["max_tokens"], 3000)
            seen.append(prompt)
            return response(UPDATED.decode(), 80) if len(seen) == 1 else response(DIFF, 20)

        self.post.side_effect = respond
        report, directory = self.run_comparison()

        self.assertEqual(self.post.call_count, 2)
        self.assertEqual([row["model_calls"] for row in report["rows"]], [1, 1])
        self.assertEqual([row["output_tokens"] for row in report["rows"]], [80, 20])
        self.assertTrue(all(row["success"] for row in report["rows"]))
        self.assertTrue(report["reported_models_match"])
        self.assertTrue(report["complete"])
        self.approval.assert_called_once_with("Apply this patch? [y/N] ")
        for mode in ("whole-file", "diff"):
            self.assertEqual((directory / mode / "factorial.py").read_bytes(), UPDATED)
        self.assertEqual((directory / "whole-file/model-response.redacted.txt").read_bytes(), UPDATED)
        self.assertEqual((directory / "diff/model-response.redacted.txt").read_text(), DIFF)
        self.assertTrue(all(row["failure_stage"] is None for row in report["rows"]))
        self.assertEqual((directory / "baseline.txt").read_bytes(), BASELINE)
        self.assertEqual(json.loads((directory / "report.json").read_text()), report)
        self.assertEqual(self.behavior.call_count, 2)
        self.assertEqual([call.args[1] for call in self.behavior.call_args_list],
                         [experiment.PYTHON_IMAGE, experiment.PYTHON_IMAGE])
        self.assertEqual(report["scenario"], "help")
        self.assertEqual(report["request"], experiment.REQUEST)
        self.assertEqual(report["check_arguments"], [list(args) for args in experiment.CHECKS])

    def test_negative_error_scenario_uses_identical_sources_request_and_checks(self):
        prompts = []

        def respond(*args, **kwargs):
            directory = next(self.results.iterdir())
            if not prompts:
                for mode in ("whole-file", "diff"):
                    self.assertEqual((directory / mode / "factorial.py").read_bytes(), BASELINE)
            payload = kwargs["json"]
            prompt = payload["messages"][-1]["content"]
            self.assertIn(BASELINE.decode(), prompt)
            self.assertEqual(payload["model"], "test/fixed")
            self.assertEqual(payload["max_tokens"], 3000)
            if "Return only a unified diff" in prompt:
                self.assertTrue(prompt.endswith("BEGIN REQUEST\n" + experiment.NEGATIVE_ERROR_REQUEST
                                                + "\nEND REQUEST"))
                self.assertIn("BEGIN EXAMPLE DIFF\n", prompt)
                self.assertIn("BEGIN SOURCE\n", prompt)
            else:
                self.assertTrue(prompt.endswith("Developer request:\n" + experiment.NEGATIVE_ERROR_REQUEST))
            prompts.append(prompt)
            return response(UPDATED.decode(), 80) if len(prompts) == 1 else response(DIFF, 20)

        self.post.side_effect = respond
        report, directory = self.run_comparison(scenario="negative-error")

        self.assertEqual(report["scenario"], "negative-error")
        self.assertEqual(report["request"], experiment.NEGATIVE_ERROR_REQUEST)
        self.assertEqual(report["check_arguments"], [["-3"], ["5"], ["5", "--verbose"], ["0"]])
        self.assertEqual(self.post.call_count, 2)
        self.assertEqual([row["model_calls"] for row in report["rows"]], [1, 1])
        self.assertEqual([row["output_tokens"] for row in report["rows"]], [80, 20])
        for call in self.behavior.call_args_list:
            self.assertEqual(call.kwargs, {"scenario": "negative-error"})
        for row in report["rows"]:
            self.assertTrue(row["success"])
            self.assertEqual(row["cost_usd"], 0)
            self.assertEqual(row["retries"], 0)
            self.assertEqual(row["total_elapsed_seconds"],
                             row["elapsed_seconds"] + row["test_elapsed_seconds"])
            self.assertTrue((directory / row["model_response_file"]).is_file())
        self.assertEqual((directory / "whole-file/model-response.redacted.txt").read_bytes(), UPDATED)
        self.assertEqual((directory / "diff/model-response.redacted.txt").read_text(), DIFF)
        self.approval.assert_called_once()

    def test_unknown_scenario_stops_before_preflight_or_api_calls(self):
        with self.assertRaisesRegex(ValueError, "Unknown comparison scenario"):
            self.run_comparison(scenario="unknown")
        self.preflight.assert_not_called()
        self.post.assert_not_called()
        self.assertFalse(self.results.exists())

    def test_cli_routes_selected_scenario_without_running_a_comparison(self):
        report = {"rows": [], "reported_models_match": True}
        for selected in ("help", "negative-error"):
            with self.subTest(scenario=selected):
                arguments = ["compare_edits", "--model", "test/fixed", "--workspace", str(self.source)]
                if selected != "help":
                    arguments += ["--scenario", selected]
                with (patch("sys.argv", arguments),
                      patch.object(experiment, "run_comparison", return_value=(report, self.results)) as run):
                    self.assertEqual(experiment.main(), 0)
                self.assertEqual(run.call_args.kwargs, {"scenario": selected})
        self.post.assert_not_called()

    def test_failed_patch_cannot_be_successful_even_when_old_tests_pass(self):
        self.post.side_effect = [response(UPDATED.decode()), response(DIFF.replace("-value = 1", "-value = 999"))]
        report, directory = self.run_comparison()

        row = report["rows"][1]
        self.assertEqual(row["edit_status"], "failed")
        self.assertEqual(row["test_result"], "passed")
        self.assertFalse(row["success"])
        self.assertEqual(row["output_tokens"], 17)
        self.assertEqual((directory / "diff/factorial.py").read_bytes(), BASELINE)
        self.assertEqual(row["failure_stage"], "git_check")
        self.assertIn("error:", row["git_stderr"])
        self.approval.assert_not_called()
        self.assertEqual(self.post.call_count, 2)

    def test_truncation_retains_metrics_and_does_not_retry_or_fall_back(self):
        self.post.side_effect = [response(UPDATED.decode()), response(DIFF, 3000, reason="length")]
        report, directory = self.run_comparison()
        row = report["rows"][1]
        self.assertFalse(row["success"])
        self.assertEqual(row["output_tokens"], 3000)
        self.assertIn("truncated", row["error"])
        self.assertEqual(row["retries"], 0)
        self.assertEqual(self.post.call_count, 2)
        self.assertEqual((directory / "diff/factorial.py").read_bytes(), BASELINE)
        self.assertEqual(row["failure_stage"], "model_response")
        self.assertEqual((directory / row["model_response_file"]).read_text(), DIFF)

    def test_malformed_reply_is_saved_before_rejection_without_repair(self):
        malformed = DIFF.removesuffix("\n")
        self.post.side_effect = [response(UPDATED.decode()), response(malformed)]

        report, directory = self.run_comparison()

        row = report["rows"][1]
        self.assertEqual((directory / row["model_response_file"]).read_bytes(), malformed.encode())
        self.assertEqual(row["failure_stage"], "git_check")
        self.assertIn("corrupt patch", row["git_stderr"])
        self.assertFalse(row["success"])
        self.assertEqual((directory / "diff/factorial.py").read_bytes(), BASELINE)
        self.approval.assert_not_called()
        self.assertEqual(self.post.call_count, 2)

    def test_recount_accepts_counts_without_rewriting_saved_response(self):
        diff = DIFF.replace("@@ -1,2 +1,2 @@", "@@ -1,99 +1,7 @@")
        self.post.side_effect = [response(UPDATED.decode()), response(diff)]

        report, directory = self.run_comparison()

        row = report["rows"][1]
        self.assertTrue(row["success"])
        self.assertEqual(row["edit_status"], "applied")
        self.assertEqual((directory / row["model_response_file"]).read_bytes(), diff.encode())
        self.assertEqual((directory / "diff/factorial.py").read_bytes(), UPDATED)
        self.approval.assert_called_once()
        self.assertEqual(self.post.call_count, 2)

    def test_response_is_saved_before_user_approval(self):
        def approve(prompt):
            directory = next(self.results.iterdir())
            self.assertEqual((directory / "diff/model-response.redacted.txt").read_text(), DIFF)
            self.assertEqual((directory / "diff/factorial.py").read_bytes(), BASELINE)
            return "yes"

        self.approval.side_effect = approve
        report, _ = self.run_comparison()
        self.assertTrue(report["rows"][1]["success"])

    def test_header_and_syntax_failures_are_distinguished_and_preserve_source(self):
        bad_syntax = "".join(difflib.unified_diff(
            BASELINE.decode().splitlines(keepends=True),
            "value = (\nprint(value)\n".splitlines(keepends=True),
            fromfile="a/factorial.py", tofile="b/factorial.py",
        ))
        for reply, stage in ((DIFF.replace("+++ b/factorial.py", "+++ b/other.py"), "headers"),
                             (bad_syntax, "syntax_check")):
            with self.subTest(stage=stage):
                self.post.side_effect = [response(UPDATED.decode()), response(reply)]
                report, directory = self.run_comparison()
                row = report["rows"][1]
                self.assertEqual(row["failure_stage"], stage)
                self.assertIsNone(row["git_stderr"])
                self.assertEqual((directory / "diff/factorial.py").read_bytes(), BASELINE)
                self.assertEqual((directory / row["model_response_file"]).read_text(), reply)
        self.approval.assert_not_called()

    def test_redaction_affects_only_documentation_and_preview(self):
        updated = b"value = 2\nprint('test-key')\n"
        diff = "".join(difflib.unified_diff(
            BASELINE.decode().splitlines(keepends=True), updated.decode().splitlines(keepends=True),
            fromfile="a/factorial.py", tofile="b/factorial.py",
        ))
        self.post.side_effect = [response(UPDATED.decode()), response(diff)]

        report, directory = self.run_comparison()

        row = report["rows"][1]
        self.assertTrue(row["success"])
        self.assertEqual((directory / "diff/factorial.py").read_bytes(), updated)
        saved = (directory / row["model_response_file"]).read_text()
        self.assertEqual(saved, diff.replace("test-key", "[REDACTED]"))
        self.assertNotIn("test-key", str(self.output.call_args_list))

    def test_git_error_is_redacted_and_records_check_stage(self):
        failure = subprocess.CompletedProcess([], 1, "", "error: corrupt patch near test-key\n")
        with patch("harness.patch_editor.subprocess.run", return_value=failure):
            report, directory = self.run_comparison()

        row = report["rows"][1]
        self.assertEqual(row["failure_stage"], "git_check")
        self.assertEqual(row["git_stderr"], "error: corrupt patch near [REDACTED]\n")
        self.assertNotIn("test-key", (directory / "report.json").read_text())
        self.assertEqual((directory / "diff/factorial.py").read_bytes(), BASELINE)

    def test_recording_failure_stops_edit_before_applying_or_overwriting(self):
        with patch.object(experiment, "save_model_response", side_effect=OSError("Disk full")):
            report, directory = self.run_comparison()

        for row in report["rows"]:
            self.assertEqual(row["failure_stage"], "response_recording")
            self.assertEqual((directory / row["mode"] / "factorial.py").read_bytes(), BASELINE)
            self.assertFalse(row["success"])
        self.approval.assert_not_called()

    def test_missing_measurements_are_unavailable_and_zero_cost_is_not_missing(self):
        first = response(UPDATED.decode())
        del first.json.return_value["usage"]
        self.post.side_effect = [first, response(DIFF)]
        report, _ = self.run_comparison()
        self.assertEqual(report["rows"][0]["output_tokens"], "unavailable")
        self.assertEqual(report["rows"][0]["cost_usd"], "unavailable")
        self.assertEqual(report["rows"][1]["cost_usd"], 0.0)

    def test_cancellation_is_recorded_without_publishing_the_candidate(self):
        self.approval.return_value = "n"
        report, directory = self.run_comparison()
        self.assertEqual(report["rows"][1]["edit_status"], "cancelled")
        self.assertFalse(report["rows"][1]["success"])
        self.assertEqual((directory / "diff/factorial.py").read_bytes(), BASELINE)

    def test_approval_wait_is_excluded_from_edit_time(self):
        ticks = [0, 2, 2, 3, 10, 11, 111, 112, 112, 113]
        with patch.object(experiment.time, "perf_counter", side_effect=ticks):
            report, _ = self.run_comparison()
        self.assertEqual([row["elapsed_seconds"] for row in report["rows"]], [2, 2])
        self.assertEqual(report["rows"][1]["approval_wait_seconds"], 100)
        self.assertEqual([row["test_elapsed_seconds"] for row in report["rows"]], [1, 1])
        self.assertEqual([row["total_elapsed_seconds"] for row in report["rows"]], [3, 3])

    def test_different_reported_models_are_visible_instead_of_claiming_a_fair_comparison(self):
        self.post.side_effect = [response(UPDATED.decode(), model="test/one"), response(DIFF, model="test/two")]
        report, _ = self.run_comparison()
        self.assertFalse(report["reported_models_match"])

    def test_router_ids_are_rejected_before_preflight_or_api_calls(self):
        for model in ("openrouter/free", "openrouter/auto", "missing-slash", "test/with space"):
            with self.subTest(model=model):
                with self.assertRaisesRegex(ValueError, "specific model"):
                    self.run_comparison(model)
        self.post.assert_not_called()
        self.preflight.assert_not_called()
        self.assertFalse(self.results.exists())

    def test_unavailable_docker_stops_before_model_calls(self):
        self.preflight.side_effect = RuntimeError("Docker unavailable")
        with self.assertRaisesRegex(RuntimeError, "Docker unavailable"):
            self.run_comparison()
        self.post.assert_not_called()
        self.assertFalse(self.results.exists())

    def test_previous_run_is_preserved_and_errors_are_redacted(self):
        _, first = self.run_comparison()
        saved = (first / "report.json").read_bytes()
        self.post.side_effect = [RuntimeError("Request failed with test-key"), response(DIFF)]
        report, second = self.run_comparison()
        self.assertNotEqual(first, second)
        self.assertEqual((first / "report.json").read_bytes(), saved)
        self.assertNotIn("test-key", (second / "report.json").read_text())
        self.assertIn("[REDACTED]", report["rows"][0]["error"])

    def test_unverified_behavior_does_not_count_as_success(self):
        self.behavior.return_value = {"status": "unverified", "checks": [], "reason": "timeout"}
        report, _ = self.run_comparison()
        self.assertTrue(all(not row["success"] for row in report["rows"]))


class TestDockerBehaviorChecks(unittest.TestCase):

    def completed(self, stdout="", stderr="", code=0):
        return subprocess.CompletedProcess([], code, stdout, stderr)

    def test_container_flags_clean_environment_and_program_exit_code(self):
        def docker(*args, **kwargs):
            if args[0] == "start":
                self.assertEqual(kwargs, {"timeout": 5, "check": False})
                return self.completed("120\n")
            if args[0] == "inspect":
                return self.completed(json.dumps({"ExitCode": 0, "OOMKilled": False, "Running": False}))
            return self.completed()

        source = Path(tempfile.gettempdir()) / "factorial.py"
        with patch.object(experiment, "_docker", side_effect=docker) as runner:
            result = experiment._docker_case(source, "fixed-image", ("5",))
        self.assertEqual(result["status"], "passed")
        create = runner.call_args_list[0].args
        for flag, value in (("--network", "none"), ("--user", "65534:65534"),
                            ("--memory", "128m"), ("--memory-swap", "128m"),
                            ("--cpus", "0.5"), ("--pids-limit", "16"), ("--cap-drop", "ALL")):
            self.assertEqual(create[create.index(flag) + 1], value)
        self.assertIn("--read-only", create)
        self.assertIn("no-new-privileges=true", create)
        self.assertIn(f"type=bind,source={source.resolve()},target=/demo/factorial.py,readonly", create)
        self.assertIn("-i", create)
        self.assertNotIn("--env-file", create)
        self.assertNotIn("-e", create)
        self.assertEqual(runner.call_args_list[-1].args[:2], ("rm", "--force"))

    def test_timeout_is_unverified_and_container_is_removed(self):
        def docker(*args, **kwargs):
            if args[0] == "start":
                raise subprocess.TimeoutExpired(["docker", "start"], 5)
            return self.completed()

        with patch.object(experiment, "_docker", side_effect=docker) as runner:
            result = experiment._docker_case(Path("factorial.py"), "image", ("5",))
        self.assertEqual(result["status"], "unverified")
        self.assertIn("timed out", result["reason"])
        self.assertEqual(runner.call_args_list[-1].args[:2], ("rm", "--force"))

    def test_behavior_expectations_include_new_feature_and_regressions(self):
        self.assertTrue(experiment._matches(("--help",), "Usage: factorial.py <n> [--verbose]\n", "", 0))
        self.assertFalse(experiment._matches(("--help",), "120\n", "", 0))
        self.assertTrue(experiment._matches(("-3",), "", "Argument must be non-negative\n", 1))
        self.assertFalse(experiment._matches(("-3",), "1\n", "", 0))

    def test_both_formats_use_the_identical_check_list(self):
        with patch.object(experiment, "_docker_case", return_value={"status": "passed"}) as check:
            with tempfile.TemporaryDirectory() as root:
                experiment.run_behavior_tests(Workspace(root), "fixed-image")
        self.assertEqual([call.args[2] for call in check.call_args_list], list(experiment.CHECKS))

    def test_negative_error_checks_require_value_exit_status_and_unchanged_results(self):
        cases = (
            (("-3",), "", "Argument must be non-negative: -3\n", 1, True),
            (("-3",), "", "Argument must be non-negative\n", 1, False),
            (("-3",), "", "Argument must be non-negative: -3\n", 0, False),
            (("-3",), "unexpected\n", "Argument must be non-negative: -3\n", 1, False),
            (("5",), "120\n", "", 0, True),
            (("5",), "120\n", "", 1, False),
            (("5", "--verbose"), "1 * 2 = 2\n2 * 3 = 6\n6 * 4 = 24\n24 * 5 = 120\n120\n", "", 0, True),
            (("5", "--verbose"), "120\n", "", 0, False),
            (("0",), "1\n", "", 0, True),
            (("0",), "0\n", "", 0, False),
            (("0",), "1\n", "error", 0, False),
            (("0",), "1\n", "", 1, False),
        )
        for args, stdout, stderr, code, expected in cases:
            with self.subTest(args=args, stdout=stdout, stderr=stderr, code=code):
                self.assertEqual(experiment._matches(args, stdout, stderr, code,
                                                    scenario="negative-error"), expected)
        # The old scenario deliberately accepts the old negative message.
        self.assertTrue(experiment._matches(("-3",), "", "Argument must be non-negative\n", 1))

    def test_negative_error_scenario_routes_the_same_four_checks(self):
        with patch.object(experiment, "_docker_case", return_value={"status": "passed"}) as check:
            with tempfile.TemporaryDirectory() as root:
                result = experiment.run_behavior_tests(Workspace(root), "fixed-image",
                                                       scenario="negative-error")
        self.assertEqual(result["status"], "passed")
        self.assertEqual([call.args[2] for call in check.call_args_list],
                         [("-3",), ("5",), ("5", "--verbose"), ("0",)])
        self.assertTrue(all(call.kwargs == {"scenario": "negative-error"}
                            for call in check.call_args_list))

    def test_docker_case_passes_scenario_to_output_validation(self):
        def docker(*args, **kwargs):
            if args[0] == "start":
                return self.completed("1\n")
            if args[0] == "inspect":
                return self.completed(json.dumps({"ExitCode": 0, "Running": False, "OOMKilled": False}))
            return self.completed()

        with patch.object(experiment, "_docker", side_effect=docker):
            result = experiment._docker_case(Path("factorial.py"), "fixed-image", ("0",),
                                             scenario="negative-error")
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["exit_code"], 0)


if __name__ == "__main__":
    unittest.main()
