import unittest
import traceback
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

# Import the client without reading a local .env file.
with patch("dotenv.load_dotenv"):
    from harness.llm_client import ask_model, generate_python_code, generate_unified_diff


class TestOpenRouterResponse(unittest.TestCase):

    def setUp(self):
        environment = patch.dict(
            "os.environ", {"OPENROUTER_API_KEY": "test-key"}, clear=True
        )
        environment.start()
        self.addCleanup(environment.stop)

        post = patch("harness.llm_client.requests.post")
        self.mock_post = post.start()
        self.addCleanup(post.stop)

        self.response = self.mock_post.return_value
        self.response.ok = True
        self.response.status_code = 200
        self.response.json.return_value = {
            "choices": [{
                "finish_reason": "stop",
                "message": {"content": "print(120)\n"},
            }]
        }

    def test_accept_complete_response_and_keep_request_bounds(self):
        self.assertEqual(ask_model("test-model", "Calculate factorial"), "print(120)\n")

        self.mock_post.assert_called_once()
        arguments = self.mock_post.call_args.kwargs
        self.assertEqual(arguments["timeout"], 30)
        self.assertEqual(arguments["json"]["max_tokens"], 3000)
        self.assertEqual(arguments["json"]["model"], "test-model")

    def test_reject_truncation_even_when_content_is_valid_python(self):
        choice = self.response.json.return_value["choices"][0]
        choice["finish_reason"] = "length"

        with self.assertRaisesRegex(RuntimeError, "truncated"):
            generate_python_code("test-model", "Calculate factorial")

    def test_reject_missing_or_unsupported_finish_reason(self):
        choice = self.response.json.return_value["choices"][0]
        del choice["finish_reason"]
        with self.assertRaisesRegex(RuntimeError, "finish_reason=stop"):
            ask_model("test-model", "request")

        for reason in (None, "tool_calls", "content_filter", "error", "unknown", 1, []):
            with self.subTest(reason=reason):
                choice["finish_reason"] = reason
                with self.assertRaisesRegex(RuntimeError, "finish_reason=stop"):
                    ask_model("test-model", "request")

    def test_reject_invalid_json(self):
        self.response.json.side_effect = ValueError("Invalid JSON")

        with self.assertRaisesRegex(RuntimeError, "invalid JSON"):
            ask_model("test-model", "request")

    def test_reject_non_object_response(self):
        for data in (None, [], "unexpected", 1):
            with self.subTest(data=data):
                self.response.json.return_value = data
                with self.assertRaisesRegex(RuntimeError, "JSON object"):
                    ask_model("test-model", "request")

    def test_reject_missing_or_invalid_choices(self):
        for data in ({}, {"choices": []}, {"choices": None}, {"choices": {}}):
            with self.subTest(data=data):
                self.response.json.return_value = data
                with self.assertRaisesRegex(RuntimeError, "choices list"):
                    ask_model("test-model", "request")

    def test_reject_non_object_choice(self):
        for choice in (None, "unexpected", []):
            with self.subTest(choice=choice):
                self.response.json.return_value = {"choices": [choice]}
                with self.assertRaisesRegex(RuntimeError, "choice must be an object"):
                    ask_model("test-model", "request")

    def test_reject_missing_or_invalid_message(self):
        choice = self.response.json.return_value["choices"][0]
        del choice["message"]
        with self.assertRaisesRegex(RuntimeError, "message must be an object"):
            ask_model("test-model", "request")

        for message in (None, [], "unexpected"):
            with self.subTest(message=message):
                choice["message"] = message
                with self.assertRaisesRegex(RuntimeError, "message must be an object"):
                    ask_model("test-model", "request")

    def test_reject_missing_empty_or_non_string_content(self):
        message = self.response.json.return_value["choices"][0]["message"]
        del message["content"]
        with self.assertRaisesRegex(RuntimeError, "content must be a non-empty string"):
            ask_model("test-model", "request")

        for content in (None, "", " \n\t", 123, [], {}):
            with self.subTest(content=content):
                message["content"] = content
                with self.assertRaisesRegex(RuntimeError, "content must be a non-empty string"):
                    ask_model("test-model", "request")

    def test_reject_http_error(self):
        self.response.ok = False
        self.response.status_code = 429
        self.response.json.return_value = {"error": {"message": "Rate limit exceeded"}}

        with self.assertRaisesRegex(RuntimeError, "OpenRouter error 429: Rate limit exceeded"):
            ask_model("test-model", "request")

    def test_reject_api_error_even_with_http_success(self):
        self.response.json.return_value["error"] = {"message": "Generation failed"}

        with self.assertRaisesRegex(RuntimeError, "Generation failed"):
            ask_model("test-model", "request")

    def test_handle_malformed_http_error_body(self):
        self.response.ok = False
        self.response.status_code = 500

        for error in (None, [], "unexpected", {"message": []}):
            with self.subTest(error=error):
                self.response.json.return_value = {"error": error}
                with self.assertRaisesRegex(RuntimeError, "OpenRouter error 500: Unknown API error"):
                    ask_model("test-model", "request")


class TestDiffGeneration(unittest.TestCase):

    @patch("harness.llm_client.ask_model")
    def test_requests_only_unified_diff_and_returns_reply_unchanged(self, mock_ask):
        source = "# Unicode: שלום\r\nvalue = 1\r\n"
        request = "Change value to 2"
        reply = "--- a/factorial.py\n+++ b/factorial.py\n@@ -1 +1 @@\n-value = 1\n+value = 2\n"
        mock_ask.return_value = reply

        self.assertEqual(generate_unified_diff("test-model", request, source), reply)

        mock_ask.assert_called_once()
        model, prompt = mock_ask.call_args.args
        self.assertEqual(model, "test-model")
        self.assertIn("Return only a unified diff with surrounding context lines.", prompt)
        self.assertIn("--- a/factorial.py\n+++ b/factorial.py\n", prompt)
        self.assertIn("Do not include Markdown, explanations, or code fences.", prompt)
        self.assertIn("@@ -old_start,old_count +new_start,new_count @@", prompt)
        self.assertIn("Count context and removed lines in old_count", prompt)
        self.assertIn("count context and added lines in new_count", prompt)
        self.assertIn("with one space", prompt)
        self.assertIn("removed line with '-'", prompt)
        self.assertIn("added line with '+'", prompt)
        self.assertIn("final diff line, with LF", prompt)
        self.assertIn("\\ No newline at end of file", prompt)
        self.assertIn("Source ends with a newline: yes.", prompt)
        self.assertTrue(prompt.endswith(
            f"Current factorial.py contents:\nBEGIN SOURCE\n{source}\nEND SOURCE\n\n"
            f"Developer request:\nBEGIN REQUEST\n{request}\nEND REQUEST"
        ))

    @patch("harness.llm_client.ask_model", side_effect=RuntimeError("truncated"))
    def test_model_failure_propagates_without_retry(self, mock_ask):
        with self.assertRaisesRegex(RuntimeError, "truncated"):
            generate_unified_diff("test-model", "Change value", "value = 1\n")

        mock_ask.assert_called_once()

    @patch("harness.llm_client.ask_model", return_value="unmodified reply")
    def test_prompt_identifies_source_without_final_newline(self, mock_ask):
        self.assertEqual(generate_unified_diff("test-model", "Change value", "value = 1"),
                         "unmodified reply")
        prompt = mock_ask.call_args.args[1]
        self.assertIn("Source ends with a newline: no.", prompt)
        self.assertIn("Current factorial.py contents:\nBEGIN SOURCE\nvalue = 1\nEND SOURCE", prompt)

    @patch("harness.llm_client.ask_model", return_value="unmodified reply")
    def test_prompt_example_applies_with_git_and_produces_exact_example_result(self, mock_ask):
        generate_unified_diff("test-model", "Change only the actual source", "actual = 42")
        prompt = mock_ask.call_args.args[1]

        def extract(name):
            begin = f"BEGIN EXAMPLE {name}\n"
            end = f"END EXAMPLE {name}\n"
            self.assertEqual(prompt.count(begin), 1)
            self.assertEqual(prompt.count(end), 1)
            return prompt.split(begin, 1)[1].split(end, 1)[0]

        source, expected, diff = (extract(name) for name in ("SOURCE", "RESULT", "DIFF"))
        self.assertEqual(source, "value = 1\nprint(value)\n")
        self.assertEqual(expected, "value = 2\nprint(value)\n")
        self.assertIn("do not copy its path or contents", prompt)
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary).resolve()
            target = directory / "example.py"
            target.write_bytes(source.encode("utf-8"))
            environment = {
                "PATH": os.environ.get("PATH", os.defpath),
                "GIT_CEILING_DIRECTORIES": str(directory.parent),
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                "LC_ALL": "C",
            }
            for arguments in (["git", "apply", "-p1", "--check"], ["git", "apply", "-p1"]):
                result = subprocess.run(arguments, input=diff, text=True, capture_output=True,
                                        cwd=directory, env=environment, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
                if "--check" in arguments:
                    self.assertEqual(target.read_bytes(), source.encode("utf-8"))
            self.assertEqual(target.read_bytes(), expected.encode("utf-8"))
        mock_ask.assert_called_once()

    @patch("harness.llm_client.ask_model", return_value="unmodified reply")
    def test_delimiters_preserve_source_and_request_without_normalizing(self, mock_ask):
        for source in ("", "value = 1", "value = 1\n", "# שלום\r\nvalue = 1\r\n\r\n"):
            with self.subTest(source=source):
                request = "Change value\nKeep remaining code\n"
                generate_unified_diff("test-model", request, source)
                prompt = mock_ask.call_args.args[1]
                captured = prompt.split("BEGIN SOURCE\n", 1)[1].split("\nEND SOURCE", 1)[0]
                captured_request = prompt.split("BEGIN REQUEST\n", 1)[1].rsplit("\nEND REQUEST", 1)[0]
                self.assertEqual(captured, source)
                self.assertEqual(captured_request, request)


class TestCodeGeneration(unittest.TestCase):

    def setUp(self):
        environment = patch.dict(
            "os.environ", {"OPENROUTER_API_KEY": "test-key"}, clear=True
        )
        environment.start()
        self.addCleanup(environment.stop)

    @patch("harness.llm_client.ask_model")
    def test_reject_invalid_python(self, mock_ask):
        mock_ask.return_value = "for i in range(5):"

        with self.assertRaises(ValueError):
            generate_python_code(
                "test-model",
                "Create a Python loop"
            )

        mock_ask.assert_called_once()

    @patch("harness.llm_client.ask_model")
    def test_syntax_error_preview_is_limited_and_escapes_control_characters(self, mock_ask):
        code = "```python\n\t\x1b[31m" + "x" * 250 + "END_OF_RESPONSE"
        mock_ask.return_value = code

        with self.assertRaises(ValueError) as caught:
            generate_python_code("test-model", "Create factorial")

        message = str(caught.exception)
        self.assertIn(repr(code[:200]), message)
        self.assertNotIn(repr(code[:201]), message)
        self.assertNotIn("END_OF_RESPONSE", message)
        self.assertNotIn("\x1b", message)
        self.assertIn("\\n", message)
        self.assertIn("\\t", message)

    @patch("harness.llm_client.ask_model")
    def test_active_key_is_redacted_before_preview_is_truncated(self, mock_ask):
        key = "custom-active-credential-for-test"
        prefix = "```python\n" + "x" * 180
        mock_ask.return_value = prefix + key + "tail"

        with patch.dict("os.environ", {"OPENROUTER_API_KEY": key}):
            with self.assertRaises(ValueError) as caught:
                generate_python_code("test-model", "Create factorial")

        message = str(caught.exception)
        self.assertIn(repr((prefix + "[REDACTED]tail")[:200]), message)
        self.assertNotIn(key[:10], message)

    @patch("harness.llm_client.ask_model")
    def test_preview_redacts_recognizable_credentials(self, mock_ask):
        credentials = (
            "sk-or-v1-fake-openrouter-key",
            "sk-proj-fake-key",
            "ghp_fakeGithubToken123",
            "github_pat_fakeToken123",
            "AIzaFakeGoogleToken123",
            "Bearer fake-bearer-token",
        )
        for credential in credentials:
            with self.subTest(credential=credential):
                mock_ask.return_value = "```python\n" + credential
                with self.assertRaises(ValueError) as caught:
                    generate_python_code("test-model", "Create factorial")

                message = str(caught.exception)
                self.assertNotIn(credential, message)
                self.assertIn("[REDACTED]", message)

    @patch("harness.llm_client.ask_model", return_value="```python\ninvalid")
    def test_error_details_and_displayed_traceback_do_not_leak_secret(self, mock_ask):
        original = SyntaxError(
            "invalid syntax near test-key",
            ("<unknown>", 1, 1, "test-key invalid source"),
        )
        with patch("harness.llm_client.ast.parse", side_effect=original):
            with self.assertRaises(ValueError) as caught:
                generate_python_code("test-model", "Create factorial")

        displayed = "".join(traceback.format_exception(caught.exception))
        self.assertNotIn("test-key", displayed)
        self.assertNotIn("invalid source", displayed)
        self.assertIn("[REDACTED]", displayed)


if __name__ == "__main__":
    unittest.main()
