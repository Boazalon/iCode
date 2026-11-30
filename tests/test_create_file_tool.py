"""Creation, automatic verification and repair through mocked native tool rounds."""

import difflib
import json
from unittest.mock import patch

from test_run_tests_tool import NativeToolFixture, assistant, call, test_result
from harness.docker_test_runner import _snapshot


def create(identifier="create_1", path="new.py", content="value = 1\n"):
    return call(identifier, "create_file", {"path": path, "content": content})


class TestCreateFileTool(NativeToolFixture):
    def setUp(self):
        super().setUp()
        approval = patch("builtins.input", return_value="yes")
        self.approval = approval.start()
        self.addCleanup(approval.stop)

    def test_creation_runs_same_suite_once_and_returns_feedback_with_original_id(self):
        original_tests = self.test_file.read_bytes()
        self.messages = iter([assistant(create()), assistant()])
        events = []
        run = self.run_loop(observer=events.append)
        self.assertEqual((run.model_calls, run.stop_reason, run.file_created, run.verification_status),
                         (2, "model_finished", True, "passed"))
        self.assertFalse(run.patch_applied)
        self.assertFalse(run.creation_cancelled)
        self.assertEqual((self.root / "new.py").read_bytes(), b"value = 1\n")
        self.docker.assert_called_once()
        self.approval.assert_called_once_with("Create this file? [y/N] ")
        self.assertEqual(self.test_file.read_bytes(), original_tests)
        feedback = self.sent[1]["messages"][-1]
        self.assertEqual(feedback["tool_call_id"], "create_1")
        result = json.loads(feedback["content"])
        self.assertEqual((result["status"], result["tests"]["status"], result["tests"]["exit_code"]),
                         ("success", "passed", 0))
        requested = next(event for event in events if event["event"] == "tests_requested")
        self.assertEqual(requested["tool"], "create_file")
        self.assertEqual(requested["test_timeout_seconds"], 15)
        self.assertNotIn("value = 1", json.dumps(events))

    def test_last_call_still_creates_and_tests_without_another_model_request(self):
        self.messages = iter([assistant(create())])
        run = self.run_loop(limit=1)
        self.assertEqual((run.stop_reason, run.model_calls, run.file_created, run.verification_status),
                         ("call_limit", 1, True, "passed"))
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.tool_results(run)[0]["tests"]["status"], "passed")
        self.docker.assert_called_once()

    def test_cancelled_rejected_and_existing_targets_do_not_trigger_tests(self):
        self.messages = iter([assistant(create()), assistant()])
        self.approval.return_value = "n"
        run = self.run_loop()
        self.assertEqual((run.file_created, run.creation_cancelled, run.patch_cancelled), (False, True, False))
        self.assertFalse((self.root / "new.py").exists())
        self.docker.assert_not_called()
        self.approval.reset_mock()
        self.approval.return_value = "yes"
        self.messages = iter([assistant(create("existing", "factorial.py"), create("syntax", content="if :"),
                                         create("protected", "tests/new.py")), assistant()])
        run = self.run_loop()
        self.assertEqual([row["code"] for row in self.tool_results(run)],
                         ["file_exists", "invalid_python", "tests_protected"])
        self.assertFalse(run.file_created)
        self.approval.assert_not_called()
        self.docker.assert_not_called()

    def test_failed_or_unverified_suite_retains_created_file_without_false_success(self):
        for status, reason in (("failed", None), ("unverified", "timeout"), ("unverified", "no_tests"),
                               ("unverified", "docker_unavailable")):
            with self.subTest(status=status, reason=reason):
                (self.root / "new.py").unlink(missing_ok=True)
                self.result = test_result(status, reason)
                self.messages = iter([assistant(create()), assistant()])
                run = self.run_loop()
                self.assertEqual((run.file_created, run.verification_status, run.verification_reason), (True, status, reason))
                self.assertTrue((self.root / "new.py").exists())
                self.assertEqual(self.tool_results(run)[0]["status"], "success")

    def test_failed_creation_tests_can_guide_normal_read_and_diff_repair(self):
        versions = []
        def verify_source(workspace, **kwargs):
            kwargs["test_baseline"].verify(workspace.root)
            content = (self.root / "new.py").read_bytes()
            versions.append(content)
            result = test_result("passed" if content == b"value = 2\n" else "failed")
            result.source_hash = _snapshot(workspace.root)
            return result
        self.docker.side_effect = verify_source
        difference = "".join(difflib.unified_diff(["value = 1\n"], ["value = 2\n"],
                                                 fromfile="a/new.py", tofile="b/new.py"))
        self.messages = iter([assistant(create()), assistant(
            call("read_1", "read_file", {"path": "new.py"}),
            call("repair_1", "apply_diff", {"path": "new.py", "diff": difference})), assistant()])
        run = self.run_loop()
        results = [row for row in self.tool_results(run) if "tests" in row]
        self.assertEqual([row["tests"]["status"] for row in results], ["failed", "passed"])
        self.assertEqual(versions, [b"value = 1\n", b"value = 2\n"])
        self.assertTrue(run.file_created)
        self.assertTrue(run.patch_applied)
        self.assertEqual(run.verification_status, "passed")
        self.assertEqual((self.approval.call_count, self.docker.call_count, run.model_calls), (2, 2, 3))

    def test_tests_changed_during_approval_block_creation_and_stop_loop(self):
        def approve(prompt):
            self.test_file.write_text("# external change\n")
            return "yes"
        self.approval.side_effect = approve
        self.messages = iter([assistant(create())])
        run = self.run_loop(limit=1)
        self.assertEqual((run.stop_reason, run.verification_status, run.file_created),
                         ("test_integrity_error", "unverified", False))
        self.assertEqual(self.tool_results(run)[0]["code"], "tests_changed")
        self.assertFalse((self.root / "new.py").exists())
        self.docker.assert_not_called()

    def test_previous_pass_is_invalidated_before_created_file_tests_can_interrupt(self):
        self.messages = iter([assistant(call()), assistant(create())])
        original = self.docker.side_effect
        def interrupt(workspace, **kwargs):
            if (self.root / "new.py").exists():
                raise KeyboardInterrupt()
            return original(workspace, **kwargs)
        self.docker.side_effect = interrupt
        run = self.run_loop()
        self.assertEqual((run.file_created, run.stop_reason, run.verification_status, run.verification_reason),
                         (True, "user_interrupted", "unverified", "tests_not_completed"))
        self.assertTrue((self.root / "new.py").exists())
        span = next(row for row in self.uploads[-1]["logs"] if row["span_name"] == "create_file")
        self.assertEqual((span["metadata"]["test_trigger"], span["metadata"]["test_status"]),
                         ("after_create_file", "unverified"))

    def test_approval_interrupt_creates_nothing_and_does_not_run_tests(self):
        self.approval.side_effect = KeyboardInterrupt()
        self.messages = iter([assistant(create())])
        run = self.run_loop()
        self.assertEqual((run.stop_reason, run.file_created), ("user_interrupted", False))
        self.assertFalse((self.root / "new.py").exists())
        self.docker.assert_not_called()

    def test_cancellation_retains_previous_verified_state(self):
        self.messages = iter([assistant(call()), assistant(create()), assistant()])
        self.approval.return_value = "n"
        run = self.run_loop()
        self.assertEqual((run.verification_status, run.file_created, run.creation_cancelled), ("passed", False, True))
        self.assertEqual(self.docker.call_count, 1)

    def test_trace_contains_linked_creation_and_test_metadata_only(self):
        content = '# private new source marker router-fake-key respan-fake-key\nvalue = 1\n'
        self.messages = iter([assistant(create(content=content)), assistant()])
        self.run_loop()
        rows = self.uploads[-1]["logs"]
        span = next(row for row in rows if row["span_name"] == "create_file")
        model = next(row for row in rows if row["span_unique_id"] == span["metadata"]["model_span_id"])
        self.assertEqual(model["span_name"], "openrouter.chat")
        self.assertEqual(span["metadata"]["tool_call_id"], "create_1")
        self.assertEqual((span["metadata"]["outcome"], span["metadata"]["test_trigger"],
                          span["metadata"]["test_status"], span["metadata"]["tests_passed"]),
                         ("success", "after_create_file", "passed", 1))
        payload = json.dumps(rows)
        for forbidden in ("new.py", "private new source marker", "value = 1", "router-fake-key", "respan-fake-key",
                          "private stdout sentinel", "tests.test_visible", "arguments", "content"):
            self.assertNotIn(forbidden, payload)
        self.assertNotIn("router-fake-key", self.console.getvalue())
        self.assertNotIn("respan-fake-key", self.console.getvalue())

    def test_trace_export_failure_does_not_repeat_creation_or_suite(self):
        self.messages = iter([assistant(create()), assistant()])
        self.export_failure = True
        run = self.run_loop()
        self.assertEqual((run.model_calls, run.file_created, run.verification_status, run.tracing.code),
                         (2, True, "passed", "timeout"))
        self.docker.assert_called_once()
        self.approval.assert_called_once()

    def test_cli_displays_creation_separately_from_patch_and_prints_automatic_tests(self):
        self.messages = iter([assistant(create()), assistant()])
        output = self.run_cli(["Create a new helper.", "yes"])
        for text in ("Tool requested: create_file", "New file preview for new.py:",
                     "Tool result: create_file -> created", "Automatic tests after file creation",
                     "Test suite timeout: 15 seconds", "File created: yes", "Creation cancelled: no",
                     "Patch applied: no", "Model calls made: 2", "Verification: passed"):
            self.assertIn(text, output)
        self.assertLess(output.index("New file preview"), output.index("Automatic tests after file creation"))

    def test_external_change_after_created_file_tests_invalidates_verification(self):
        self.messages = iter([assistant(create()), assistant()])
        original = self.post.side_effect
        def changed(url, **kwargs):
            from harness.llm_client import API_URL
            if url == API_URL and len(self.sent) == 1:
                (self.root / "new.py").write_bytes(b"value = 3\n")
            return original(url, **kwargs)
        self.post.side_effect = changed
        run = self.run_loop()
        self.assertTrue(run.file_created)
        self.assertEqual((run.verification_status, run.verification_reason),
                         ("unverified", "workspace_changed_since_tests"))

    def test_duplicate_batch_ids_are_rejected_before_creation(self):
        self.messages = iter([assistant(create(), create())])
        run = self.run_loop()
        self.assertEqual(run.stop_reason, "protocol_error")
        self.assertFalse((self.root / "new.py").exists())
        self.approval.assert_not_called()
        self.docker.assert_not_called()
