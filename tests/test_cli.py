import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# Import the CLI without reading a local .env file.
with patch("dotenv.load_dotenv"):
    from harness.cli import main


INITIAL_CODE = (
    "def factorial(n):\n"
    "    return 1 if n == 0 else n * factorial(n - 1)\n"
)
UPDATED_CODE = INITIAL_CODE + "\nprint(factorial(5))\n"


class TestCLIFileRequests(unittest.TestCase):

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name)
        self.target = self.workspace / "factorial.py"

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
                "message": {"content": UPDATED_CODE},
            }]
        }

    def run_cli(self, request):
        arguments = [
            "icode", "--model", "test-model",
            "--workspace", str(self.workspace),
        ]
        with (
            patch("sys.argv", arguments),
            patch("builtins.input", return_value=request) as user_input,
            patch("builtins.print") as output,
        ):
            main()

        user_input.assert_called_once_with("You > ")
        return output

    def test_create_program_when_file_does_not_exist(self):
        request = "Create a factorial program"

        self.run_cli(request)

        self.assertEqual(self.target.read_text(encoding="utf-8"), UPDATED_CODE)
        self.mock_post.assert_called_once()
        prompt = self.mock_post.call_args.kwargs["json"]["messages"][-1]["content"]
        self.assertIn(request, prompt)
        self.assertIn("complete, runnable Python program", prompt)
        self.assertNotIn("Current factorial.py contents:", prompt)

    def test_modify_program_sends_full_current_file_and_writes_full_reply(self):
        self.target.write_text(INITIAL_CODE, encoding="utf-8")
        request = "Keep factorial and add an example that prints factorial(5)"

        self.run_cli(request)

        self.assertEqual(self.target.read_text(encoding="utf-8"), UPDATED_CODE)
        self.mock_post.assert_called_once()
        prompt = self.mock_post.call_args.kwargs["json"]["messages"][-1]["content"]
        self.assertIn(request, prompt)
        self.assertIn(f"Current factorial.py contents:\n{INITIAL_CODE}", prompt)
        self.assertIn("Return the entire updated file, including unchanged code.", prompt)

    def test_existing_empty_file_uses_update_instructions(self):
        self.target.write_text("", encoding="utf-8")

        self.run_cli("Implement factorial")

        self.assertEqual(self.target.read_text(encoding="utf-8"), UPDATED_CODE)
        self.mock_post.assert_called_once()
        prompt = self.mock_post.call_args.kwargs["json"]["messages"][-1]["content"]
        self.assertIn("Current factorial.py contents:\n", prompt)
        self.assertIn("Return the entire updated file", prompt)

    def test_invalid_reply_preserves_existing_file_or_leaves_new_file_absent(self):
        for existing in (False, True):
            for reason, content in (("length", UPDATED_CODE), ("stop", "for n in range(5):")):
                with self.subTest(existing=existing, finish_reason=reason):
                    if existing:
                        self.target.write_text(INITIAL_CODE, encoding="utf-8")
                    self.response.json.return_value["choices"][0] = {
                        "finish_reason": reason,
                        "message": {"content": content},
                    }
                    self.mock_post.reset_mock()

                    output = self.run_cli("Create or update factorial")

                    self.mock_post.assert_called_once()
                    self.assertIn("iCode failed:", output.call_args.args[0])
                    if existing:
                        self.assertEqual(self.target.read_text(encoding="utf-8"), INITIAL_CODE)
                    else:
                        self.assertFalse(self.target.exists())

    def test_cli_displays_redacted_preview_without_saving_invalid_code(self):
        self.response.json.return_value["choices"][0]["message"]["content"] = (
            "```python\n# test-key\nprint(120)\n```"
        )

        for existing in (False, True):
            with self.subTest(existing=existing):
                if existing:
                    self.target.write_text(INITIAL_CODE, encoding="utf-8")

                output = self.run_cli("Create factorial")

                message = output.call_args.args[0]
                self.assertIn("iCode failed:", message)
                self.assertIn("Response preview", message)
                self.assertIn("```python\\n", message)
                self.assertIn("[REDACTED]", message)
                self.assertNotIn("test-key", message)
                self.assertNotIn("Authorization", message)
                if existing:
                    self.assertEqual(self.target.read_text(encoding="utf-8"), INITIAL_CODE)
                else:
                    self.assertFalse(self.target.exists())

    def test_read_error_stops_before_model_call_or_file_write(self):
        self.target.write_text(INITIAL_CODE, encoding="utf-8")

        with patch("harness.cli.Workspace.read_file", side_effect=PermissionError("Read denied")):
            output = self.run_cli("Update factorial")

        self.mock_post.assert_not_called()
        self.assertEqual(self.target.read_text(encoding="utf-8"), INITIAL_CODE)
        output.assert_called_with("iCode failed: Read denied")


if __name__ == "__main__":
    unittest.main()
