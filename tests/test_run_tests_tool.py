"""Native run_tests integration with fake provider, tracing and Docker results."""

from contextlib import redirect_stdout
import copy
from dataclasses import asdict
import difflib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

import requests

with patch("dotenv.load_dotenv"):
    from harness.cli import main
    from harness.llm_client import API_URL
    from harness.tool_loop import run_tool_loop

from harness.docker_test_runner import DockerTestResult, TEST_COMMAND, DEFAULT_TIMEOUT, _snapshot
from harness.test_integrity import TestBaseline
from harness.tools import TOOL_DEFINITIONS, WorkspaceTools
from harness.tracing import RESPAN_URL, RunTrace
from harness.workspace import Workspace


def call(identifier="test_1", name="run_tests", arguments=None):
    return {"id": identifier, "type": "function", "function": {
        "name": name, "arguments": json.dumps({} if arguments is None else arguments)}}


def assistant(*calls):
    return ({"role": "assistant", "content": None, "tool_calls": list(calls)} if calls
            else {"role": "assistant", "content": "Done."})


def test_result(status="passed", reason=None):
    failed = status == "failed"
    report = None if status == "unverified" else {
        "schema_version": 1, "complete": True, "subtests": [], "suite_issues": [],
        "tests": [{"id": "tests.test_visible.Example.test_value", "outcome": "failed" if failed else "passed",
                   "issues": [{"kind": "failure", "exception_type": "AssertionError",
                               "message": "wrong result router-fake-key respan-fake-key",
                               "traceback": "private traceback sentinel /private/example"}] if failed else []}],
    }
    return DockerTestResult(status=status, reason=reason, stdout="private stdout sentinel router-fake-key",
                            stderr="private stderr sentinel respan-fake-key", exit_code=None if report is None else int(failed),
                            report=report, counts={} if report is None else {"passed": int(not failed), "failed": int(failed)})


class NativeToolFixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        (self.root / "tests").mkdir()
        self.test_file = self.root / "tests/test_visible.py"
        self.test_file.write_text("# fixed authored test fixture\n")
        (self.root / "factorial.py").write_bytes(b"value = 1\n")
        self.workspace = Workspace(str(self.root))
        environment = patch.dict("os.environ", {"OPENROUTER_API_KEY": "router-fake-key", "RESPAN_API_KEY": "respan-fake-key"}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        http = patch("requests.post", side_effect=self.respond)
        self.post = http.start()
        self.addCleanup(http.stop)
        docker = patch("harness.tools.run_demo_tests", side_effect=self.simulate_tests)
        self.docker = docker.start()
        self.addCleanup(docker.stop)
        unexpected = patch("harness.docker_test_runner._docker", side_effect=AssertionError("Unexpected live Docker call"))
        unexpected.start()
        self.addCleanup(unexpected.stop)
        self.messages = iter([assistant(call()), assistant()])
        self.sent = []
        self.uploads = []
        self.result = test_result()
        self.export_failure = False
        self.console = io.StringIO()

    def simulate_tests(self, workspace, **kwargs):
        self.assertIsNotNone(kwargs["test_baseline"])
        kwargs["test_baseline"].verify(workspace.root)
        result = copy.deepcopy(self.result)
        result.source_hash = _snapshot(workspace.root)
        result.tests_hash = kwargs["test_baseline"].digest
        return result

    def respond(self, url, **kwargs):
        if url == API_URL:
            self.sent.append(copy.deepcopy(kwargs["json"]))
            message = next(self.messages)
            response = Mock(ok=True, status_code=200)
            response.json.return_value = {"choices": [{"finish_reason": "tool_calls" if message.get("tool_calls") else "stop", "message": message}]}
            return response
        self.assertEqual(url, RESPAN_URL)
        self.uploads.append(copy.deepcopy(kwargs["json"]))
        if self.export_failure:
            raise requests.Timeout("private export sentinel")
        response = Mock(status_code=201)
        response.json.return_value = {"success_count": len(kwargs["json"]["logs"]), "error_count": 0, "errors": []}
        return response

    def run_loop(self, limit=5, observer=None):
        with redirect_stdout(self.console):
            return run_tool_loop("test/model", "Run the demo tests.", self.workspace,
                                 max_model_calls=limit, on_tool_event=observer)

    def run_cli(self, answers=None):
        argv = ["icode", "--mode", "tools", "--model", "test/model", "--workspace", str(self.root)]
        with patch("sys.argv", argv), patch("builtins.input", side_effect=answers or ["Run the tests."]) as user_input, redirect_stdout(self.console):
            self.cli_input = user_input
            main()
        return self.console.getvalue()

    def tool_results(self, run):
        return [json.loads(row["content"]) for row in run.messages if row["role"] == "tool"]


class TestNativeRunTests(NativeToolFixture):
    def test_schema_has_no_command_or_test_selection_arguments(self):
        schema = next(item["function"]["parameters"] for item in TOOL_DEFINITIONS if item["function"]["name"] == "run_tests")
        self.assertEqual(schema, {"type": "object", "properties": {}, "required": [], "additionalProperties": False})

    def test_native_result_reaches_next_model_request_with_original_id(self):
        run = self.run_loop()
        result = self.tool_results(run)[0]
        self.assertEqual((result["status"], result["tests"]["status"], result["tests"]["exit_code"]), ("success", "passed", 0))
        self.assertEqual(result["tests"]["counts"], {"passed": 1, "failed": 0})
        sent = self.sent[1]["messages"][-1]
        self.assertEqual((sent["role"], sent["tool_call_id"]), ("tool", "test_1"))
        self.assertEqual(json.loads(sent["content"]), result)
        self.assertIn("private stdout sentinel", result["tests"]["stdout"])
        self.assertIn("private stderr sentinel", result["tests"]["stderr"])
        self.assertEqual((run.model_calls, run.stop_reason), (2, "model_finished"))
        self.assertEqual(self.docker.call_count, 1)
        self.assertEqual(self.docker.call_args.kwargs["announce"], False)

    def test_failure_is_test_feedback_not_an_api_failure(self):
        self.result = test_result("failed")
        run = self.run_loop()
        result = self.tool_results(run)[0]
        self.assertEqual((result["status"], result["tests"]["status"], result["tests"]["exit_code"]), ("success", "failed", 1))
        self.assertIn("wrong result", result["tests"]["report"]["tests"][0]["issues"][0]["message"])
        self.assertEqual(run.stop_reason, "model_finished")

    def test_infrastructure_outcomes_keep_unverified_and_the_reason(self):
        for reason in ("docker_unavailable", "timeout", "no_tests", "invalid_report"):
            with self.subTest(reason=reason):
                self.result = test_result("unverified", reason)
                self.messages = iter([assistant(call()), assistant()])
                result = self.tool_results(self.run_loop())[0]
                self.assertEqual((result["status"], result["code"], result["tests"]["status"]), ("error", reason, "unverified"))

    def test_nonempty_or_wrong_arguments_never_run_docker(self):
        values = [{"command": "echo success"}, {"tests": ["test_one"]}, {"timeout": 999}, {"workspace": "/other"}, [], "{}", True]
        calls = [call("invalid_" + str(index), arguments=value) for index, value in enumerate(values)]
        bad_json = call("invalid_json")
        bad_json["function"]["arguments"] = "{broken"
        null_arguments = call("null_arguments")
        null_arguments["function"]["arguments"] = "null"
        self.messages = iter([assistant(*calls, bad_json, null_arguments), assistant()])
        results = self.tool_results(self.run_loop())
        self.assertTrue(all(result["code"] == "invalid_arguments" for result in results))
        self.docker.assert_not_called()

    def test_direct_tool_without_a_captured_baseline_fails_closed(self):
        result = WorkspaceTools(self.workspace).execute("run_tests", {})
        self.assertEqual(result["tests"]["status"], "unverified")
        self.assertEqual(result["code"], "test_baseline_unavailable")
        self.docker.assert_not_called()

    def test_baseline_is_captured_once_before_model_and_reused(self):
        self.messages = iter([assistant(call("first"), call("second")), assistant()])
        original = self.post.side_effect
        with patch("harness.tool_loop.TestBaseline.capture", wraps=TestBaseline.capture) as capture:
            def check_capture(url, **kwargs):
                self.assertEqual(capture.call_count, 1)
                return original(url, **kwargs)
            self.post.side_effect = check_capture
            self.run_loop()
        first, second = self.docker.call_args_list
        self.assertIs(first.kwargs["test_baseline"], second.kwargs["test_baseline"])
        self.assertEqual(self.docker.call_count, 2)  # Explicit requests really execute.

    def test_missing_test_tree_stops_before_first_model_request(self):
        shutil.rmtree(self.root / "tests")
        run = self.run_loop()
        self.assertEqual((run.stop_reason, run.model_calls), ("test_baseline_error", 0))
        self.assertEqual(run.test_baseline_error, "missing_tests_directory")
        self.assertEqual(self.sent, [])
        self.docker.assert_not_called()

    def test_detected_test_change_blocks_remaining_actions_without_losing_ids(self):
        self.messages = iter([assistant(call("first"), call("second"), call("read", "read_file", {"path": "factorial.py"}))])
        def mutate(workspace, **kwargs):
            self.test_file.write_text("# externally changed\n")
            return copy.deepcopy(self.result)
        self.docker.side_effect = mutate
        run = self.run_loop()
        self.assertEqual((run.stop_reason, run.model_calls), ("test_integrity_error", 1))
        self.assertEqual([row["tool_call_id"] for row in run.messages if row["role"] == "tool"], ["first", "second", "read"])
        self.assertEqual([row.get("code") for row in self.tool_results(run)], [None, "tests_changed", "tests_changed"])
        self.assertEqual(self.docker.call_count, 1)

    def test_test_change_in_final_model_reply_is_not_silently_accepted(self):
        original = self.post.side_effect
        self.messages = iter([assistant()])
        def mutate(url, **kwargs):
            if url == API_URL:
                self.test_file.write_text("# changed during response\n")
            return original(url, **kwargs)
        self.post.side_effect = mutate
        self.assertEqual(self.run_loop().stop_reason, "test_integrity_error")

    def test_last_allowed_call_executes_tests_and_keeps_unsent_result_locally(self):
        self.messages = iter([assistant(call())])
        run = self.run_loop(limit=1)
        self.assertEqual((run.stop_reason, run.model_calls), ("call_limit", 1))
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.tool_results(run)[0]["tests"]["status"], "passed")
        self.assertFalse(any(row["role"] == "tool" for row in self.sent[0]["messages"]))
        self.assertEqual(self.docker.call_count, 1)

    def test_applied_patch_automatically_runs_tests_once(self):
        before, after = b"value = 1\n", b"value = 2\n"
        difference = "".join(difflib.unified_diff(before.decode().splitlines(keepends=True), after.decode().splitlines(keepends=True), fromfile="a/factorial.py", tofile="b/factorial.py"))
        self.messages = iter([assistant(call("read", "read_file", {"path": "factorial.py"}), call("edit", "apply_diff", {"path": "factorial.py", "diff": difference})), assistant()])
        with patch("builtins.input", return_value="yes") as approve:
            run = self.run_loop()
        self.assertTrue(run.patch_applied)
        self.assertEqual((self.root / "factorial.py").read_bytes(), after)
        approve.assert_called_once()
        self.assertEqual(self.docker.call_count, 1)
        self.assertEqual(run.verification_status, "passed")

    def test_runner_exception_is_unverified_without_retries_or_raw_error(self):
        self.docker.side_effect = RuntimeError("private exception sentinel")
        result = self.tool_results(self.run_loop())[0]
        self.assertEqual(result["tests"]["status"], "unverified")
        self.assertEqual(result["code"], "runner_error")
        self.assertNotIn("private exception sentinel", json.dumps(result))
        self.assertEqual(self.docker.call_count, 1)

    def test_feedback_redacts_keys_without_mutating_original_result(self):
        self.result = test_result("failed")
        original = asdict(self.result)
        run = self.run_loop()
        payload = json.dumps(self.tool_results(run))
        self.assertNotIn("router-fake-key", payload)
        self.assertNotIn("respan-fake-key", payload)
        self.assertIn("[REDACTED]", payload)
        self.assertEqual(asdict(self.result), original)
        self.assertNotIn("private stdout sentinel", repr(run))

    def test_cli_displays_command_timeout_counts_names_and_errors_once(self):
        self.result = test_result("failed")
        shown = self.run_cli()
        self.assertEqual(shown.count("Test command: " + " ".join(TEST_COMMAND)), 1)
        self.assertIn(f"Test suite timeout: {DEFAULT_TIMEOUT} seconds", shown)
        self.assertIn("Test result: failed", shown)
        self.assertIn("Tests passed: 0; failed: 1", shown)
        self.assertIn("tests.test_visible.Example.test_value", shown)
        self.assertIn("wrong result", shown)
        self.assertIn("Test exit code: 1", shown)
        self.assertNotIn("router-fake-key", shown)
        self.assertNotIn("respan-fake-key", shown)
        self.assertNotIn("private stdout sentinel", shown)

    def test_cli_does_not_invent_counts_for_a_missing_report(self):
        self.result = test_result("unverified", "invalid_report")
        shown = self.run_cli()
        self.assertIn("Test result: unverified (invalid_report)", shown)
        self.assertIn("Tests passed: unavailable; failed: unavailable", shown)
        self.assertIn("Test exit code: unavailable", shown)

    def test_cli_reports_baseline_failure_with_zero_model_calls(self):
        shutil.rmtree(self.root / "tests")
        shown = self.run_cli()
        self.assertIn("Stop reason: test_baseline_error", shown)
        self.assertIn("Model calls made: 0", shown)
        self.assertIn("Test integrity: unverified (missing_tests_directory)", shown)

    def test_respan_contains_only_allowed_test_metadata(self):
        self.result = test_result("failed")
        self.run_loop()
        rows = self.uploads[-1]["logs"]
        tool = next(row for row in rows if row["span_name"] == "run_tests")
        self.assertEqual(set(tool["metadata"]), {"round", "model_span_id", "tool_call_id", "outcome", "test_status", "tests_passed", "tests_failed", "test_exit_code", "test_trigger"})
        self.assertEqual(tool["metadata"]["test_status"], "failed")
        self.assertEqual(tool["metadata"]["tests_failed"], 1)
        exported = json.dumps(rows)
        for forbidden in ("private stdout sentinel", "private stderr sentinel", "private traceback sentinel", "/private/example", "tests.test_visible", "wrong result", "router-fake-key", "respan-fake-key"):
            self.assertNotIn(forbidden, exported)

    def test_respan_ignores_unknown_fields_and_invalid_metadata(self):
        trace = RunTrace("test/model", 1)
        trace.record({"event": "model_start", "round": 1})
        trace.record({"event": "model_end", "round": 1, "attempted": True, "outcome": "success"})
        trace.record({"event": "tool_start", "round": 1, "tool": "run_tests", "tool_call_id": "test_1"})
        trace.record({"event": "tool_end", "round": 1, "tool_call_id": "test_1", "outcome": "success", "test_status": "private sentinel",
                      "test_counts": {"passed": True, "failed": "private sentinel", "error": -1, "skipped": 2}, "test_exit_code": True,
                      "stdout": "private sentinel", "report": {"private": "sentinel"}})
        trace.finish(stop_reason="model_finished", model_calls=1)
        metadata = self.uploads[-1]["logs"][-1]["metadata"]
        self.assertEqual(metadata["tests_skipped"], 2)
        self.assertNotIn("test_status", metadata)
        self.assertNotIn("test_exit_code", metadata)
        self.assertNotIn("tests_passed", metadata)
        self.assertNotIn("private sentinel", json.dumps(self.uploads[-1]))

    def test_tracing_failure_does_not_repeat_tests_or_model_requests(self):
        self.export_failure = True
        run = self.run_loop()
        self.assertEqual((run.tracing.status, run.tracing.code), ("error", "timeout"))
        self.assertEqual(self.docker.call_count, 1)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.tool_results(run)[0]["tests"]["status"], "passed")


if __name__ == "__main__":
    unittest.main()
