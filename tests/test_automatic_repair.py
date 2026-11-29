"""Automatic verification and iterative repair with no live model/Docker calls."""

import copy
import difflib
import json
from unittest.mock import patch

from harness.docker_test_runner import _snapshot
import test_run_tests_tool as native


def read(identifier="read_1", path="factorial.py"):
    return native.call(identifier, "read_file", {"path": path})


def edit(before=1, after=2, identifier="edit_1", path="factorial.py"):
    difference = "".join(difflib.unified_diff(
        [f"value = {before}\n"], [f"value = {after}\n"], fromfile="a/" + path, tofile="b/" + path,
    ))
    return native.call(identifier, "apply_diff", {"path": path, "diff": difference})


class TestAutomaticRepair(native.NativeToolFixture):
    def setUp(self):
        super().setUp()
        approval = patch("builtins.input", return_value="yes")
        self.approval = approval.start()
        self.addCleanup(approval.stop)
        self.observed_sources = []

    def check_source(self, expected):
        """Generate fake test feedback from bytes, never execute fixture code."""
        def run(workspace, **kwargs):
            kwargs["test_baseline"].verify(workspace.root)
            content = (workspace.root / "factorial.py").read_bytes()
            self.observed_sources.append(content)
            result = native.test_result("passed" if content == expected else "failed")
            result.source_hash = _snapshot(workspace.root)
            result.tests_hash = kwargs["test_baseline"].digest
            return result
        self.docker.side_effect = run

    def queue_patch(self):
        self.messages = iter([native.assistant(read(), edit()), native.assistant()])

    def test_automatic_failure_then_reread_repair_and_success(self):
        original_tests = self.test_file.read_bytes()
        self.check_source(b"value = 3\n")
        self.messages = iter([
            native.assistant(read(), edit()),
            native.assistant(read("read_2"), edit(2, 3, "edit_2")),
            native.assistant(),
        ])
        original = self.post.side_effect
        def see_failed_state(url, **kwargs):
            if url == native.API_URL and len(self.sent) == 1:
                self.assertEqual((self.root / "factorial.py").read_bytes(), b"value = 2\n")
                feedback = json.loads(kwargs["json"]["messages"][-1]["content"])
                self.assertEqual((feedback["status"], feedback["tests"]["status"], feedback["tests"]["exit_code"]), ("success", "failed", 1))
            return original(url, **kwargs)
        self.post.side_effect = see_failed_state
        run = self.run_loop()
        edits = [row for row in run.messages if row.get("tool_call_id") in ("edit_1", "edit_2")]
        self.assertEqual([json.loads(row["content"])["tests"]["status"] for row in edits], ["failed", "passed"])
        self.assertEqual(self.observed_sources, [b"value = 2\n", b"value = 3\n"])
        self.assertEqual((run.patch_applied, run.verification_status, run.stop_reason, run.model_calls), (True, "passed", "model_finished", 3))
        self.assertEqual(self.approval.call_count, 2)
        self.assertEqual(self.docker.call_count, 2)
        self.assertIs(self.docker.call_args_list[0].kwargs["test_baseline"], self.docker.call_args_list[1].kwargs["test_baseline"])
        self.assertEqual(self.test_file.read_bytes(), original_tests)
        reread = json.loads(next(row["content"] for row in run.messages if row.get("tool_call_id") == "read_2"))
        self.assertEqual(reread["content"], "value = 2\n")

    def test_explicit_failed_test_then_patch_and_automatic_pass(self):
        self.check_source(b"value = 2\n")
        self.messages = iter([native.assistant(native.call()), native.assistant(read(), edit()), native.assistant()])
        run = self.run_loop()
        results = self.tool_results(run)
        self.assertEqual([row["tests"]["status"] for row in results if "tests" in row], ["failed", "passed"])
        self.assertEqual(self.observed_sources, [b"value = 1\n", b"value = 2\n"])
        self.assertEqual((self.docker.call_count, self.approval.call_count, run.model_calls), (2, 1, 3))
        self.assertEqual(run.verification_status, "passed")

    def test_model_finished_does_not_turn_failed_tests_into_success(self):
        self.check_source(b"value = 3\n")
        self.queue_patch()
        run = self.run_loop()
        self.assertEqual((run.patch_applied, run.verification_status, run.stop_reason), (True, "failed", "model_finished"))
        self.assertEqual((self.root / "factorial.py").read_bytes(), b"value = 2\n")

    def test_latest_failed_edit_replaces_previous_success(self):
        self.check_source(b"value = 2\n")
        self.messages = iter([native.assistant(read(), edit()), native.assistant(read("read_2"), edit(2, 3, "edit_2")), native.assistant()])
        run = self.run_loop()
        self.assertEqual(run.verification_status, "failed")
        self.assertEqual(self.observed_sources, [b"value = 2\n", b"value = 3\n"])

    def test_unverified_tests_preserve_publication_and_controlled_reason(self):
        for reason in ("docker_unavailable", "timeout", "invalid_report", "no_tests", "cleanup_failed"):
            with self.subTest(reason=reason):
                (self.root / "factorial.py").write_bytes(b"value = 1\n")
                self.result = native.test_result("unverified", reason)
                self.queue_patch()
                run = self.run_loop()
                patch_result = self.tool_results(run)[1]
                self.assertEqual((patch_result["status"], patch_result["tests"]["status"]), ("success", "unverified"))
                self.assertEqual((run.patch_applied, run.verification_status, run.verification_reason), (True, "unverified", reason))
                self.assertEqual((self.root / "factorial.py").read_bytes(), b"value = 2\n")

    def test_cancelled_patch_does_not_run_automatic_tests(self):
        self.approval.return_value = "n"
        self.queue_patch()
        run = self.run_loop()
        self.assertEqual((run.patch_applied, run.patch_cancelled, run.verification_status), (False, True, "unverified"))
        self.assertEqual(self.tool_results(run)[1]["status"], "cancelled")
        self.docker.assert_not_called()

    def test_rejected_patch_does_not_run_automatic_tests(self):
        bad = edit()
        bad["function"]["arguments"] = json.dumps({"path": "factorial.py", "diff": "invalid diff"})
        self.messages = iter([native.assistant(read(), bad), native.assistant()])
        run = self.run_loop()
        self.assertFalse(run.patch_applied)
        self.assertEqual(self.tool_results(run)[1]["code"], "patch_failed")
        self.approval.assert_not_called()
        self.docker.assert_not_called()

    def test_last_model_call_still_runs_automatic_tests_and_retains_result_locally(self):
        for status, reason in (("passed", None), ("failed", None), ("unverified", "timeout")):
            with self.subTest(status=status):
                (self.root / "factorial.py").write_bytes(b"value = 1\n")
                self.result = native.test_result(status, reason)
                self.messages = iter([native.assistant(read(), edit())])
                previous = self.docker.call_count
                run = self.run_loop(limit=1)
                self.assertEqual((run.stop_reason, run.model_calls, run.verification_status), ("call_limit", 1, status))
                self.assertEqual(self.docker.call_count - previous, 1)
                self.assertEqual(self.tool_results(run)[1]["tests"]["status"], status)
                self.assertEqual([row["tool_call_id"] for row in run.messages if row["role"] == "tool"], ["read_1", "edit_1"])
                self.assertFalse(any(row["role"] == "tool" for row in self.sent[-1]["messages"]))

    def test_interruption_after_publication_retains_edit_and_does_not_claim_verified(self):
        self.queue_patch()
        self.docker.side_effect = KeyboardInterrupt()
        run = self.run_loop()
        self.assertEqual((run.patch_applied, run.stop_reason, run.verification_status), (True, "user_interrupted", "unverified"))
        self.assertEqual(run.verification_reason, "tests_not_completed")
        self.assertEqual((self.root / "factorial.py").read_bytes(), b"value = 2\n")
        edit_span = next(row for row in self.uploads[-1]["logs"] if row["span_name"] == "apply_diff")
        self.assertEqual((edit_span["metadata"]["test_trigger"], edit_span["metadata"]["test_status"]), ("after_apply_diff", "unverified"))

    def test_stale_read_is_rejected_and_does_not_repeat_tests(self):
        self.messages = iter([native.assistant(read(), edit()), native.assistant(edit(2, 3, "edit_2")), native.assistant()])
        run = self.run_loop()
        self.assertEqual(self.tool_results(run)[2]["code"], "read_required")
        self.assertEqual(self.docker.call_count, 1)
        self.assertEqual(run.verification_status, "passed")  # Unchanged, already-tested code.

    def test_external_source_change_after_test_invalidates_current_verification(self):
        self.queue_patch()
        original = self.post.side_effect
        def change_source(url, **kwargs):
            if url == native.API_URL and len(self.sent) == 1:
                (self.root / "factorial.py").write_bytes(b"value = 99\n")
            return original(url, **kwargs)
        self.post.side_effect = change_source
        run = self.run_loop()
        self.assertEqual((run.verification_status, run.verification_reason), ("unverified", "workspace_changed_since_tests"))
        self.assertEqual(self.docker.call_count, 1)

    def test_adding_a_source_file_after_test_also_invalidates_verification(self):
        self.queue_patch()
        original = self.post.side_effect
        def add_source(url, **kwargs):
            if url == native.API_URL and len(self.sent) == 1:
                (self.root / "new_source.py").write_text("value = 4\n")
            return original(url, **kwargs)
        self.post.side_effect = add_source
        self.assertEqual(self.run_loop().verification_status, "unverified")

    def test_missing_tested_source_identity_cannot_verify_the_current_code(self):
        self.queue_patch()
        self.docker.side_effect = lambda *args, **kwargs: copy.deepcopy(self.result)
        run = self.run_loop()
        self.assertEqual((run.verification_status, run.verification_reason), ("unverified", "missing_source_identity"))

    def test_test_integrity_failure_overrides_a_previous_pass(self):
        self.queue_patch()
        original = self.post.side_effect
        def change_tests(url, **kwargs):
            if url == native.API_URL and len(self.sent) == 1:
                self.test_file.write_text("# changed after testing\n")
            return original(url, **kwargs)
        self.post.side_effect = change_tests
        run = self.run_loop()
        self.assertEqual((run.stop_reason, run.verification_status, run.verification_reason), ("test_integrity_error", "unverified", "tests_changed"))

    def test_two_file_batch_can_continue_after_intermediate_failure(self):
        (self.root / "second.py").write_bytes(b"value = 1\n")
        def verify_pair(workspace, **kwargs):
            both_updated = all((workspace.root / name).read_bytes() == b"value = 2\n" for name in ("factorial.py", "second.py"))
            result = native.test_result("passed" if both_updated else "failed")
            result.source_hash = _snapshot(workspace.root)
            return result
        self.docker.side_effect = verify_pair
        self.messages = iter([native.assistant(read(), read("read_2", "second.py"), edit(), edit(1, 2, "edit_2", "second.py")), native.assistant()])
        run = self.run_loop()
        self.assertEqual([row["tests"]["status"] for row in self.tool_results(run) if "tests" in row], ["failed", "passed"])
        self.assertEqual((run.verification_status, run.model_calls, self.docker.call_count), ("passed", 2, 2))

    def test_explicit_request_after_automatic_test_is_honored_without_an_end_of_loop_run(self):
        self.messages = iter([native.assistant(read(), edit(), native.call("explicit")), native.assistant()])
        run = self.run_loop()
        self.assertEqual((run.verification_status, self.docker.call_count), ("passed", 2))

    def test_trace_records_automatic_results_on_original_edit_spans_only(self):
        self.check_source(b"value = 3\n")
        self.messages = iter([native.assistant(read(), edit()), native.assistant(read("read_2"), edit(2, 3, "edit_2")), native.assistant()])
        self.run_loop()
        rows = self.uploads[-1]["logs"]
        edits = [row for row in rows if row["span_name"] == "apply_diff"]
        self.assertEqual([row["metadata"]["tool_call_id"] for row in edits], ["edit_1", "edit_2"])
        self.assertEqual([row["metadata"]["test_trigger"] for row in edits], ["after_apply_diff"] * 2)
        self.assertEqual([row["metadata"]["test_status"] for row in edits], ["failed", "passed"])
        self.assertFalse(any(row["span_name"] == "run_tests" for row in rows))
        self.assertEqual(rows[0]["metadata"]["verification_status"], "passed")
        for marker in ("private stdout sentinel", "private stderr sentinel", "private traceback sentinel", "wrong result", "tests.test_visible", "value = 3"):
            self.assertNotIn(marker, json.dumps(rows))

    def test_trace_failure_does_not_repeat_automatic_tests(self):
        self.queue_patch()
        self.export_failure = True
        run = self.run_loop()
        self.assertEqual((run.verification_status, self.docker.call_count, run.model_calls), ("passed", 1, 2))
        self.assertEqual(run.tracing.code, "timeout")

    def test_cli_separates_publication_failed_verification_and_model_stop(self):
        final = native.assistant()
        final["content"] = "All tests passed!"
        self.messages = iter([native.assistant(read(), edit()), final])
        self.result = native.test_result("failed")
        shown = self.run_cli(answers=["Run tests and repair.", "yes"])
        self.assertIn("Automatic tests after applied diff", shown)
        self.assertIn("Patch applied: yes", shown)
        self.assertIn("Verification: failed", shown)
        self.assertIn("Stop reason: model_finished", shown)
        self.assertNotIn("Verification: passed", shown)
        self.assertNotIn("All tests passed!", shown)

    def test_cli_full_explicit_failure_repair_and_automatic_success(self):
        self.check_source(b"value = 2\n")
        self.messages = iter([native.assistant(native.call()), native.assistant(read(), edit()), native.assistant()])
        shown = self.run_cli(answers=["Run tests and repair.", "yes"])
        self.assertLess(shown.index("Test result: failed"), shown.index("Patch preview"))
        self.assertLess(shown.index("Patch applied: factorial.py"), shown.index("Automatic tests after applied diff"))
        self.assertIn("Test result: passed", shown)
        self.assertIn("Verification: passed", shown)
        self.assertEqual((self.docker.call_count, self.cli_input.call_count), (2, 2))  # Request plus patch approval.
