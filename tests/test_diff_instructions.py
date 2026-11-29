"""Check shared format guidance at the actual (mocked) HTTP boundary."""

import copy
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

with patch("dotenv.load_dotenv"):
    from harness.llm_client import generate_unified_diff
    from harness.tool_loop import run_tool_loop

from harness.diff_instructions import unified_diff_instructions
from harness.tools import TOOL_DEFINITIONS
from harness.workspace import Workspace


class TestSharedDiffInstructions(unittest.TestCase):
    def setUp(self):
        environment = patch.dict("os.environ", {"OPENROUTER_API_KEY": "test-key"}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        http = patch("harness.llm_client.requests.post")
        self.post = http.start()
        self.addCleanup(http.stop)
        self.post.return_value = Mock(ok=True, status_code=200)
        self.post.return_value.json.return_value = {"choices": [{
            "finish_reason": "stop", "message": {"role": "assistant", "content": "Done."}}]}

    def requests_for_both_modes(self):
        source = "actual = 42\n"
        generate_unified_diff("test/model", "Change actual", source)
        diff_request = copy.deepcopy(self.post.call_args.kwargs["json"])
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "tests").mkdir()
            # No demo file exists: tools mode must obtain source through a tool.
            run = run_tool_loop("test/model", "Change actual", Workspace(directory), max_model_calls=4)
        self.assertEqual(run.stop_reason, "model_finished")
        tools_request = self.post.call_args.kwargs["json"]
        self.assertEqual(self.post.call_count, 2)
        return diff_request, tools_request

    def test_http_requests_include_same_rules_and_complete_example_once(self):
        diff_request, tools_request = self.requests_for_both_modes()
        diff_prompt = diff_request["messages"][1]["content"]
        tools_prompt = tools_request["messages"][0]["content"]
        rules_start = "Edit only this existing file;"
        rules_end = "Format example only:"
        example_start = "BEGIN EXAMPLE SOURCE\n"
        shared = unified_diff_instructions("factorial.py")
        rules = shared[shared.index(rules_start):shared.index(rules_end)]
        example = shared[shared.index(example_start):]
        for prompt in (diff_prompt, tools_prompt):
            self.assertIn(rules, prompt)
            self.assertIn(example, prompt)
            self.assertEqual(prompt.count(example_start), 1)
            self.assertIn("--- a/", prompt)
            self.assertIn("+++ b/", prompt)
        self.assertEqual(diff_request["max_tokens"], 3000)
        self.assertEqual(tools_request["max_tokens"], 6000)

    def test_native_delivery_is_not_overridden_by_plain_diff_instructions(self):
        diff_request, tools_request = self.requests_for_both_modes()
        diff_prompt = diff_request["messages"][1]["content"]
        tools_prompt = tools_request["messages"][0]["content"]
        self.assertIn("Return only a unified diff with surrounding context lines.", diff_prompt)
        self.assertNotIn("Return only a unified diff", tools_prompt)
        self.assertIn("Use native tool calling", tools_prompt)
        self.assertIn("diff string argument, not in assistant content", tools_prompt)
        self.assertIn("Within the diff argument, do not include Markdown", tools_prompt)
        self.assertNotIn("source below", tools_prompt)
        self.assertIn("path below is a placeholder", tools_prompt)
        self.assertIn("Every patch requires user approval", tools_prompt)
        self.assertNotIn("actual = 42", str(tools_request))
        self.assertNotIn("tools", diff_request)
        self.assertEqual(tools_request["tools"], TOOL_DEFINITIONS)

    def test_newline_metadata_is_linked_to_eof_marker_only_in_tools_prompt(self):
        diff_request, tools_request = self.requests_for_both_modes()
        tools_prompt = tools_request["messages"][0]["content"]
        self.assertIn("read_file reports ends_with_newline", tools_prompt)
        self.assertIn("If it is false and a hunk includes the final source line without LF", tools_prompt)
        self.assertIn("put '\\ No newline at end of file' immediately after that line", tools_prompt)
        self.assertIn("This marker does not replace the LF required", tools_prompt)
        self.assertNotIn("ends_with_newline", diff_request["messages"][1]["content"])

    def test_tool_diff_field_explains_format(self):
        _, request = self.requests_for_both_modes()
        apply = request["tools"][1]["function"]
        self.assertEqual(apply["name"], "apply_diff")
        self.assertEqual(set(apply["parameters"]["required"]), {"path", "diff"})
        self.assertFalse(apply["parameters"]["additionalProperties"])
        description = apply["parameters"]["properties"]["diff"]["description"]
        for term in ("Unified Diff", "--- a/path", "+++ b/path", "@@", "space/+/-", "context", "final LF"):
            self.assertIn(term, description)

    def test_legacy_diff_prompt_matches_pre_refactor_snapshots(self):
        # Hashes captured before extraction: protect every byte without copying
        # the shared format rules into a second source of prompt text.
        snapshots = (
            ("", "fada635771f1398c554c6e390cf7f44a14aa1bed57c4d8ef45b091ed4b19b643"),
            ("value = 1", "d7b41cc07ced91cb0243b81e60fc2d1682b1c2f8f45bbd682c145b3f72b5f9b8"),
            ("value = 1\n", "6278c9fd730162b05967f8df3f0674ba359a88a0661bc883b87c8f704e97d606"),
            ("# שלום\r\nvalue = 1\r\n\r\n", "5f1a95f2834c4d01d4e67116c79418f809ee1819a3f4254a3e9fde67574bff8e"),
        )
        for source, expected in snapshots:
            with self.subTest(source=source):
                generate_unified_diff("test/model", "Change value\nKeep remaining code\n", source)
                prompt = self.post.call_args.kwargs["json"]["messages"][1]["content"]
                self.assertEqual(hashlib.sha256(prompt.encode("utf-8")).hexdigest(), expected)
