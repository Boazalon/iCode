"""Recovery reaches the next native request but never telemetry/terminal output."""

import difflib
import json
from unittest.mock import patch

from test_run_tests_tool import NativeToolFixture, assistant, call


def edit(before="value = 1\n", after="value = 2\n", identifier="bad"):
    delta = "".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                        fromfile="a/factorial.py", tofile="b/factorial.py"))
    return call(identifier, "apply_diff", {"path": "factorial.py", "diff": delta})


class TestPatchRecoveryLoop(NativeToolFixture):
    def test_recovery_guides_next_round_without_extra_model_or_test_calls(self):
        self.messages = iter([
            assistant(call("read", "read_file", {"path": "factorial.py"}), edit("value = 9\n")),
            assistant(edit(identifier="corrected")), assistant(),
        ])
        events = []
        with patch("builtins.input", return_value="yes") as approval:
            run = self.run_loop(observer=events.append)
        feedback = json.loads(self.sent[1]["messages"][-1]["content"])
        self.assertEqual(self.sent[1]["messages"][-1]["tool_call_id"], "bad")
        self.assertEqual(feedback["recovery"]["source_context"]["text"], "value = 1\n")
        self.assertFalse(feedback["recovery"]["applied"])
        self.assertEqual((run.model_calls, run.stop_reason, run.patch_applied), (3, "model_finished", True))
        self.assertEqual(run.verification_status, "passed")
        approval.assert_called_once()
        self.docker.assert_called_once()
        self.assertNotIn("source_context", json.dumps(self.uploads))
        self.assertNotIn("source_version", json.dumps(self.uploads))
        self.assertNotIn("value = 1", json.dumps(self.uploads))
        self.assertNotIn("source_context", json.dumps(events))

    def test_final_budget_rejection_retains_recovery_without_an_extra_call(self):
        self.messages = iter([assistant(call("read", "read_file", {"path": "factorial.py"}), edit("value = 9\n"))])
        run = self.run_loop(limit=1)
        self.assertEqual((run.model_calls, run.stop_reason), (1, "call_limit"))
        self.assertIn("recovery", self.tool_results(run)[1])
        self.assertFalse(run.patch_applied)
        self.assertEqual(len(self.sent), 1)
        self.docker.assert_not_called()

    def test_source_changed_requires_real_reread_before_repair(self):
        original = self.post.side_effect
        def change(url, **kwargs):
            from harness.llm_client import API_URL
            if url == API_URL and len(self.sent) == 1:
                (self.root / "factorial.py").write_bytes(b"value = 3\n")
            return original(url, **kwargs)
        self.post.side_effect = change
        self.messages = iter([
            assistant(call("read", "read_file", {"path": "factorial.py"})),
            assistant(edit(identifier="stale")),
            assistant(edit(identifier="blocked")),
            assistant(call("fresh", "read_file", {"path": "factorial.py"}), edit("value = 3\n", identifier="correct")),
            assistant(),
        ])
        with patch("builtins.input", return_value="yes"):
            run = self.run_loop()
        results = self.tool_results(run)
        self.assertEqual(results[1]["code"], "source_changed")
        self.assertTrue(results[1]["recovery"]["requires_read_file"])
        self.assertNotIn("source_context", results[1]["recovery"])
        self.assertEqual(results[2]["code"], "read_required")
        self.assertEqual((run.model_calls, run.verification_status), (5, "passed"))

    def test_tests_protection_still_blocks_recovery_from_becoming_an_edit(self):
        self.messages = iter([assistant(call("read", "read_file", {"path": "tests/test_visible.py"}),
                                         call("edit", "apply_diff", {"path": "tests/test_visible.py", "diff": "invalid"})), assistant()])
        before = self.test_file.read_bytes()
        run = self.run_loop()
        result = self.tool_results(run)[1]
        self.assertEqual(result["code"], "tests_protected")
        self.assertIn("read-only", result["recovery"]["instruction"])
        self.assertEqual(self.test_file.read_bytes(), before)
        self.docker.assert_not_called()
