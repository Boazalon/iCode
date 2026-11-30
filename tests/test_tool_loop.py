import copy
import difflib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import requests

with patch("dotenv.load_dotenv"):
    from harness.tool_loop import run_tool_loop

from harness.workspace import Workspace
from runner_fixtures import passed_test_run


BEFORE = b"value = 1\nprint(value)\n"
AFTER = b"value = 2\nprint(value)\n"
DIFF = "".join(difflib.unified_diff(
    BEFORE.decode().splitlines(keepends=True), AFTER.decode().splitlines(keepends=True),
    fromfile="a/factorial.py", tofile="b/factorial.py"))


def call(call_id="read_1", name="read_file", arguments=None):
    if arguments is None:
        arguments = {"path": "factorial.py"}
    return {"id": call_id, "type": "function", "function": {
        "name": name, "arguments": json.dumps(arguments)}}


def assistant(*calls):
    if calls:
        return {"role": "assistant", "content": None, "tool_calls": list(calls)}
    return {"role": "assistant", "content": "Finished."}


def patch_call():
    return call("patch_1", "apply_diff", {"path": "factorial.py", "diff": DIFF})


class TestToolLoop(unittest.TestCase):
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
        env = patch.dict("os.environ", {"OPENROUTER_API_KEY": "test-key"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        http = patch("harness.llm_client.requests.post")
        self.post = http.start()
        self.addCleanup(http.stop)
        approval = patch("builtins.input", return_value="yes")
        self.approval = approval.start()
        self.addCleanup(approval.stop)
        output = patch("builtins.print")
        self.output = output.start()
        self.addCleanup(output.stop)
        self.sent = []

    def tearDown(self):
        self.assertEqual(list(self.root.rglob(".icode-patch-*")), [])

    def queue(self, *messages):
        replies = iter(messages)

        def respond(*args, **kwargs):
            self.sent.append(copy.deepcopy(kwargs["json"]))
            message = next(replies)
            response = Mock(ok=True, status_code=200)
            response.json.return_value = {"choices": [{
                "finish_reason": "tool_calls" if message.get("tool_calls") else "stop",
                "message": message}]}
            return response

        self.post.side_effect = respond

    def run_loop(self, limit=5):
        return run_tool_loop("test/model", "Update factorial.py.", self.workspace,
                             max_model_calls=limit)

    def results(self, run):
        return [json.loads(message["content"]) for message in run.messages if message["role"] == "tool"]

    def test_full_read_patch_approval_and_final_response(self):
        read = assistant(call())
        read["reasoning_details"] = [{"type": "reasoning.encrypted", "data": "opaque"}]
        original = copy.deepcopy(read)
        self.queue(read, assistant(patch_call()), assistant())

        def approve(prompt):
            self.output.assert_any_call(f"Patch preview for factorial.py:\n{DIFF}")
            self.assertEqual(self.target.read_bytes(), BEFORE)
            return "yes"

        self.approval.side_effect = approve
        run = self.run_loop()
        self.assertEqual((run.max_model_calls, run.model_calls, run.stop_reason), (5, 3, "model_finished"))
        self.assertTrue(run.patch_applied)
        self.assertFalse(run.patch_cancelled)
        self.assertEqual(self.target.read_bytes(), AFTER)
        self.assertEqual(self.results(run)[0]["content"], BEFORE.decode())
        self.assertEqual(self.results(run)[1]["status"], "success")
        self.assertEqual(run.messages[2], original)
        self.assertEqual(read, original)
        self.assertEqual(self.sent[1]["messages"], run.messages[:4])
        self.assertEqual(self.sent[2]["messages"], run.messages[:6])
        self.assertEqual([m["role"] for m in run.messages],
                         ["system", "user", "assistant", "tool", "assistant", "tool", "assistant"])

    def test_every_request_contains_all_tools_without_initial_source(self):
        self.queue(assistant(call()), assistant())
        self.run_loop()
        self.assertEqual([m["role"] for m in self.sent[0]["messages"]], ["system", "user"])
        self.assertNotIn(BEFORE.decode(), json.dumps(self.sent[0]))
        for payload in self.sent:
            self.assertEqual(payload["max_tokens"], 6000)
            self.assertEqual([t["function"]["name"] for t in payload["tools"]],
                             ["read_file", "apply_diff", "run_tests", "list_files", "read_lines", "search_text", "search_semantic", "create_file"])

    def test_read_newline_metadata_and_exact_source_reach_next_http_request(self):
        for content in (b"", b"value = 1", b"value = 1\n", "# שלום\r\n".encode()):
            with self.subTest(content=content):
                self.target.write_bytes(content)
                self.queue(assistant(call()), assistant())
                run = self.run_loop(limit=2)
                read = json.loads(self.sent[-1]["messages"][-1]["content"])
                self.assertEqual(read["content"].encode("utf-8"), content)
                self.assertIs(read["ends_with_newline"], content.endswith(b"\n"))
                self.assertEqual(self.target.read_bytes(), content)
                self.assertEqual(run.stop_reason, "model_finished")

    def test_multiple_calls_execute_in_order_with_original_ids(self):
        self.queue(assistant(call(" id α "), patch_call()), assistant())
        run = self.run_loop()
        self.assertEqual(self.target.read_bytes(), AFTER)
        self.assertEqual([m["tool_call_id"] for m in run.messages if m["role"] == "tool"],
                         [" id α ", "patch_1"])
        self.assertEqual([r["status"] for r in self.results(run)], ["success", "success"])
        self.assertEqual(run.model_calls, 2)

    def test_bad_json_and_unknown_tool_return_errors_then_model_can_continue(self):
        bad = call("bad_json")
        bad["function"]["arguments"] = "{broken"
        self.queue(assistant(call("unknown", "delete_file"), bad, call("missing", arguments={"path": "missing.py"})),
                   assistant(call()), assistant())
        run = self.run_loop()
        self.assertEqual([r.get("code") for r in self.results(run)],
                         ["unknown_tool", "invalid_arguments", "invalid_path", None])
        self.assertEqual(run.stop_reason, "model_finished")
        self.assertEqual(len(self.sent[1]["messages"]), 6)
        self.assertFalse(run.patch_applied)

    def test_non_object_extra_wrong_type_and_nonstandard_json_arguments(self):
        for raw in ('[]', 'null', '{"path":1}', '{"path":"factorial.py","workspace":"/tmp"}',
                    '{"path":NaN}', '{"path":Infinity}'):
            with self.subTest(raw=raw):
                bad = call()
                bad["function"]["arguments"] = raw
                self.queue(assistant(bad), assistant())
                run = self.run_loop()
                self.assertEqual(self.results(run)[0]["code"], "invalid_arguments")
                self.assertEqual(run.stop_reason, "model_finished")

    def test_cancelled_patch_is_returned_to_model_without_change(self):
        self.approval.return_value = "n"
        self.queue(assistant(call()), assistant(patch_call()), assistant())
        run = self.run_loop()
        self.assertEqual(self.results(run)[1]["status"], "cancelled")
        self.assertTrue(run.patch_cancelled)
        self.assertFalse(run.patch_applied)
        self.assertEqual(json.loads(self.sent[2]["messages"][-1]["content"])["status"], "cancelled")
        self.assertEqual(self.target.read_bytes(), BEFORE)

    def test_missing_duplicate_and_empty_ids_prevent_entire_batch_dispatch(self):
        missing = call()
        del missing["id"]
        for calls in ([call(), missing], [call(), call()], [call(), call("")]):
            with self.subTest(calls=calls):
                self.queue(assistant(*calls))
                with patch("harness.tool_loop.WorkspaceTools.execute") as execute:
                    run = self.run_loop()
                execute.assert_not_called()
                self.assertEqual((run.stop_reason, run.model_calls), ("protocol_error", 1))
                self.assertEqual(len(run.messages), 2)
                self.assertEqual(self.target.read_bytes(), BEFORE)

    def test_limit_one_processes_multiple_tools_but_does_not_send_results(self):
        self.queue(assistant(call(), patch_call()))
        run = self.run_loop(1)
        self.assertEqual((run.stop_reason, run.model_calls), ("call_limit", 1))
        self.assertEqual(len(self.results(run)), 2)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(len(self.sent[0]["messages"]), 2)
        self.assertTrue(run.patch_applied)
        self.assertEqual(self.target.read_bytes(), AFTER)

    def test_limit_n_stops_repeated_tool_requests_exactly_at_n(self):
        self.queue(*(assistant(call(f"read_{i}")) for i in range(4)))
        run = self.run_loop(4)
        self.assertEqual((run.stop_reason, run.model_calls, self.post.call_count), ("call_limit", 4, 4))
        self.assertEqual(len(self.results(run)), 4)
        self.assertEqual(run.messages[-1]["tool_call_id"], "read_3")

    def test_repeated_tool_errors_cannot_bypass_limit(self):
        self.queue(*(assistant(patch_call()) for _ in range(3)))
        run = self.run_loop(3)
        self.assertEqual((run.stop_reason, run.model_calls), ("call_limit", 3))
        self.assertTrue(all(r["code"] == "read_required" for r in self.results(run)))
        self.approval.assert_not_called()

    def test_plain_response_never_runs_tools_and_final_at_limit_is_finished(self):
        self.queue(assistant())
        with patch("harness.tool_loop.WorkspaceTools.execute") as execute:
            run = self.run_loop(1)
        execute.assert_not_called()
        self.assertEqual((run.stop_reason, run.model_calls), ("model_finished", 1))
        self.assertFalse(run.patch_applied)
        self.assertFalse(run.patch_cancelled)

    def test_http_failure_counts_once_without_retry(self):
        self.post.side_effect = None
        response = self.post.return_value
        response.ok = False
        response.status_code = 429
        response.json.return_value = {"error": {"message": "private sentinel"}}
        run = self.run_loop()
        self.assertEqual((run.stop_reason, run.model_calls), ("api_error", 1))
        self.post.assert_called_once()
        self.assertNotIn("private sentinel", repr(run))

    def test_http_failure_with_invalid_json_is_api_error(self):
        self.post.side_effect = None
        response = self.post.return_value
        response.ok = False
        response.status_code = 502
        response.json.side_effect = ValueError("bad gateway")
        self.assertEqual(self.run_loop().stop_reason, "api_error")

    def test_network_timeout_counts_once_without_retry(self):
        self.post.side_effect = requests.Timeout("timeout sentinel")
        run = self.run_loop()
        self.assertEqual((run.stop_reason, run.model_calls), ("api_error", 1))
        self.post.assert_called_once()

    def test_missing_key_counts_zero_http_attempts(self):
        with patch.dict("os.environ", {}, clear=True):
            run = self.run_loop()
        self.assertEqual((run.stop_reason, run.model_calls), ("api_error", 0))
        self.post.assert_not_called()

    def test_invalid_json_response_and_truncation_are_protocol_errors(self):
        for invalid_json in (True, False):
            with self.subTest(invalid_json=invalid_json):
                self.post.reset_mock()
                self.post.side_effect = None
                response = self.post.return_value
                response.ok = True
                response.status_code = 200
                response.json.side_effect = ValueError("invalid") if invalid_json else None
                response.json.return_value = {"choices": [{"finish_reason": "length", "message": assistant(call())}]}
                with patch("harness.tool_loop.WorkspaceTools.execute") as execute:
                    run = self.run_loop()
                self.assertEqual((run.stop_reason, run.model_calls), ("protocol_error", 1))
                execute.assert_not_called()
                self.post.assert_called_once()

    def test_invalid_limits_and_empty_request_fail_before_http(self):
        for limit in (0, -1, True, None, 1.5, "2"):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    self.run_loop(limit)
        with self.assertRaises(ValueError):
            run_tool_loop("test/model", " ", self.workspace)
        self.post.assert_not_called()

    def test_approved_edit_remains_after_later_http_failure(self):
        self.queue(assistant(call(), patch_call()))
        first = self.post.side_effect

        def respond(*args, **kwargs):
            if self.post.call_count == 2:
                raise requests.ConnectionError("offline")
            return first(*args, **kwargs)

        self.post.side_effect = respond
        run = self.run_loop()
        self.assertEqual((run.stop_reason, run.model_calls), ("api_error", 2))
        self.assertTrue(run.patch_applied)
        self.assertEqual(self.target.read_bytes(), AFTER)

    def test_external_change_error_is_returned_without_overwrite(self):
        self.queue(assistant(call()), assistant(patch_call()), assistant())
        original = self.post.side_effect
        changed = BEFORE + b"# manual change\n"

        def respond(*args, **kwargs):
            if self.post.call_count == 2:
                self.target.write_bytes(changed)
            return original(*args, **kwargs)

        self.post.side_effect = respond
        run = self.run_loop()
        self.assertEqual(self.results(run)[1]["code"], "source_changed")
        self.assertFalse(run.patch_applied)
        self.assertEqual(self.target.read_bytes(), changed)

    def test_model_cannot_override_workspace_or_patch_approval(self):
        self.queue(assistant(call(), call("override", "apply_diff", {
            "path": "factorial.py", "diff": DIFF, "confirm": "yes"})), assistant())
        run = self.run_loop()
        self.assertEqual(self.results(run)[1]["code"], "invalid_arguments")
        self.approval.assert_not_called()
        self.assertEqual(self.target.read_bytes(), BEFORE)

    def test_interrupt_returns_summary_and_hides_in_memory_history_from_repr(self):
        self.post.side_effect = KeyboardInterrupt()
        run = self.run_loop()
        self.assertEqual((run.stop_reason, run.model_calls), ("user_interrupted", 1))
        self.assertNotIn("Update factorial.py", repr(run))

    def test_cancelled_then_applied_patch_preserves_both_outcomes(self):
        self.approval.side_effect = ["n", "yes"]
        self.queue(assistant(call()), assistant(patch_call()), assistant(patch_call()), assistant())
        run = self.run_loop()
        self.assertTrue(run.patch_applied)
        self.assertTrue(run.patch_cancelled)
        self.assertEqual(run.model_calls, 4)
        self.assertEqual(self.target.read_bytes(), AFTER)

    def test_protocol_error_after_approved_edit_retains_edit_and_count(self):
        missing = call()
        del missing["id"]
        self.queue(assistant(call(), patch_call()), assistant(missing))
        run = self.run_loop()
        self.assertEqual((run.stop_reason, run.model_calls), ("protocol_error", 2))
        self.assertTrue(run.patch_applied)
        self.assertEqual(self.target.read_bytes(), AFTER)

    def test_malformed_envelope_stops_without_dispatch(self):
        self.post.side_effect = None
        response = self.post.return_value
        response.ok = True
        response.status_code = 200
        response.json.return_value = {"choices": []}
        with patch("harness.tool_loop.WorkspaceTools.execute") as execute:
            run = self.run_loop()
        self.assertEqual((run.stop_reason, run.model_calls), ("protocol_error", 1))
        execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
