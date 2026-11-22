import difflib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

# Import the CLI without reading a local .env file.
with patch("dotenv.load_dotenv"):
    from harness.cli import main

from harness.patch_editor import FilePatch


INITIAL_CODE = (
    "def factorial(n):\n"
    "    return 1 if n == 0 else n * factorial(n - 1)\n"
)
UPDATED_CODE = INITIAL_CODE + "\nprint(factorial(5))\n"


def make_diff(updated=UPDATED_CODE):
    return "".join(difflib.unified_diff(
        INITIAL_CODE.splitlines(keepends=True),
        updated.splitlines(keepends=True),
        fromfile="a/factorial.py", tofile="b/factorial.py",
    ))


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

    def run_cli(self, request, *, mode=None, approval=None, diagnostics=False):
        arguments = [
            "icode", "--model", "test-model",
            "--workspace", str(self.workspace),
        ]
        if mode is not None:
            arguments.extend(["--mode", mode])
        if diagnostics:
            arguments.append("--diagnostics")
        answers = [request]
        expected_inputs = [call("You > ")]
        if approval is not None:
            answers.append(approval)
            expected_inputs.append(call("Apply this patch? [y/N] "))
        with (
            patch("sys.argv", arguments),
            patch("builtins.input", side_effect=answers) as user_input,
            patch("builtins.print") as output,
        ):
            main()

        self.assertEqual(user_input.call_args_list, expected_inputs)
        return output

    def tearDown(self):
        self.assertEqual(list(self.workspace.rglob(".icode-patch-*")), [])

    def read_diagnostics(self):
        directory, = self.workspace.glob(".icode-diagnostics-*")
        return directory, json.loads((directory / "diagnostics.json").read_text())

    def test_demo_diagnostics_save_malformed_reply_and_preserve_original(self):
        self.target.write_text(INITIAL_CODE, encoding="utf-8")
        malformed = make_diff().replace("@@", "broken", 1)
        self.response.json.return_value["choices"][0]["message"]["content"] = malformed

        self.run_cli("Add example", mode="diff", diagnostics=True)

        directory, details = self.read_diagnostics()
        self.assertEqual((directory / details["model_response_file"]).read_bytes(), malformed.encode())
        self.assertEqual(details["failure_stage"], "git_check")
        self.assertIn("error:", details["git_stderr"])
        self.assertEqual(details["edit_status"], "failed")
        self.assertEqual(details["model_calls"], 1)
        self.assertEqual(self.target.read_text(encoding="utf-8"), INITIAL_CODE)
        self.mock_post.assert_called_once()

    def test_demo_diagnostics_retain_truncated_reply_without_modifying_source(self):
        self.target.write_text(INITIAL_CODE, encoding="utf-8")
        self.response.json.return_value["choices"][0] = {
            "finish_reason": "length", "message": {"content": make_diff()},
        }

        self.run_cli("Add example", mode="diff", diagnostics=True)

        directory, details = self.read_diagnostics()
        self.assertEqual(details["failure_stage"], "model_response")
        self.assertEqual((directory / details["model_response_file"]).read_text(), make_diff())
        self.assertEqual(self.target.read_text(encoding="utf-8"), INITIAL_CODE)

    def test_demo_diagnostics_redact_saved_copy_but_apply_original_reply(self):
        self.target.write_text(INITIAL_CODE, encoding="utf-8")
        updated = UPDATED_CODE + "# test-key\n"
        reply = make_diff(updated)
        self.response.json.return_value["choices"][0]["message"]["content"] = reply

        output = self.run_cli("Add example test-key", mode="diff", approval="y", diagnostics=True)

        directory, details = self.read_diagnostics()
        self.assertEqual(details["edit_status"], "applied")
        self.assertIsNone(details["failure_stage"])
        self.assertEqual(details["request"], "Add example [REDACTED]")
        self.assertEqual((directory / details["model_response_file"]).read_text(),
                         reply.replace("test-key", "[REDACTED]"))
        self.assertEqual(self.target.read_text(encoding="utf-8"), updated)
        self.assertNotIn("test-key", str(output.call_args_list))

    def test_diagnostics_remain_opt_in(self):
        self.run_cli("Create factorial")
        self.assertEqual(list(self.workspace.glob(".icode-diagnostics-*")), [])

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

    def test_explicit_whole_file_mode_creates_and_updates_without_approval(self):
        for existing in (False, True):
            with self.subTest(existing=existing):
                if existing:
                    self.target.write_text(INITIAL_CODE, encoding="utf-8")
                self.mock_post.reset_mock()

                self.run_cli("Implement factorial", mode="whole-file")

                self.assertEqual(self.target.read_text(encoding="utf-8"), UPDATED_CODE)
                self.mock_post.assert_called_once()

    def test_diff_updates_only_after_preview_and_explicit_approval(self):
        self.target.write_text(INITIAL_CODE, encoding="utf-8")
        diff = make_diff()
        self.response.json.return_value["choices"][0]["message"]["content"] = diff

        def respond(prompt):
            if prompt == "You > ":
                return "Add a factorial(5) example"
            self.assertEqual(prompt, "Apply this patch? [y/N] ")
            self.assertEqual(self.target.read_text(encoding="utf-8"), INITIAL_CODE)
            output.assert_any_call(f"Patch preview for factorial.py:\n{diff}")
            return "yes"

        arguments = [
            "icode", "--model", "test-model", "--workspace", str(self.workspace),
            "--mode", "diff",
        ]
        with (
            patch("sys.argv", arguments),
            patch("builtins.input", side_effect=respond) as user_input,
            patch("builtins.print") as output,
        ):
            main()

        self.assertEqual(user_input.call_args_list, [
            call("You > "), call("Apply this patch? [y/N] "),
        ])
        self.assertEqual(self.target.read_text(encoding="utf-8"), UPDATED_CODE)
        output.assert_any_call("Patch applied: factorial.py")
        self.mock_post.assert_called_once()

    def test_diff_cancellation_preserves_original_without_retry_or_fallback(self):
        self.target.write_text(INITIAL_CODE, encoding="utf-8")
        self.response.json.return_value["choices"][0]["message"]["content"] = make_diff()

        output = self.run_cli("Add example", mode="diff", approval="n")

        self.assertEqual(self.target.read_text(encoding="utf-8"), INITIAL_CODE)
        output.assert_any_call("Patch cancelled; original file unchanged.")
        self.mock_post.assert_called_once()

    def test_diff_missing_target_stops_before_api_call(self):
        output = self.run_cli("Create factorial", mode="diff")

        self.mock_post.assert_not_called()
        self.assertFalse(self.target.exists())
        self.assertIn("existing file inside the workspace", output.call_args.args[0])

    def test_diff_invalid_patch_preserves_original_without_approval(self):
        self.target.write_text(INITIAL_CODE, encoding="utf-8")
        for invalid, reason in (
            (make_diff().replace("@@", "broken", 1), "Patch cannot be applied"),
            (make_diff().replace("+++ b/factorial.py", "+++ b/other.py"), "only the allowed file"),
        ):
            with self.subTest(reason=reason):
                self.response.json.return_value["choices"][0]["message"]["content"] = invalid
                self.mock_post.reset_mock()

                output = self.run_cli("Add example", mode="diff")

                self.assertEqual(self.target.read_text(encoding="utf-8"), INITIAL_CODE)
                self.assertIn(reason, output.call_args.args[0])
                self.mock_post.assert_called_once()

    def test_diff_source_changed_during_model_call_is_not_overwritten(self):
        self.target.write_text(INITIAL_CODE, encoding="utf-8")
        changed = INITIAL_CODE + "# manual edit while model responds\n"
        self.response.json.return_value["choices"][0]["message"]["content"] = make_diff()

        def respond(*args, **kwargs):
            self.target.write_text(changed, encoding="utf-8")
            return self.response

        self.mock_post.side_effect = respond
        output = self.run_cli("Add example", mode="diff")

        self.assertEqual(self.target.read_text(encoding="utf-8"), changed)
        self.assertIn("File changed since it was read", output.call_args.args[0])
        self.mock_post.assert_called_once()

    def test_diff_prompt_uses_exact_snapshot_even_if_file_changes_after_capture(self):
        source = "# שלום\r\n" + INITIAL_CODE.replace("\n", "\r\n")
        self.target.write_bytes(source.encode("utf-8"))
        changed = INITIAL_CODE + "# newer version must not be sent\n"
        request = "Add an example without changing factorial"
        self.response.json.return_value["choices"][0]["message"]["content"] = make_diff()

        def capture_then_change(workspace, filename):
            editor = FilePatch(workspace, filename)
            self.mock_post.assert_not_called()
            self.target.write_text(changed, encoding="utf-8")
            return editor

        with patch("harness.cli.FilePatch", side_effect=capture_then_change) as constructor:
            output = self.run_cli(request, mode="diff")

        constructor.assert_called_once()
        self.mock_post.assert_called_once()
        prompt = self.mock_post.call_args.kwargs["json"]["messages"][-1]["content"]
        self.assertIn(f"Current factorial.py contents:\nBEGIN SOURCE\n{source}\nEND SOURCE\n\n"
                      f"Developer request:\nBEGIN REQUEST\n{request}\nEND REQUEST", prompt)
        self.assertNotIn("newer version must not be sent", prompt)
        self.assertEqual(self.target.read_text(encoding="utf-8"), changed)
        self.assertIn("File changed since it was read", output.call_args.args[0])

    def test_diff_invalid_python_is_not_previewed_approved_or_written(self):
        self.target.write_text(INITIAL_CODE, encoding="utf-8")
        invalid = INITIAL_CODE + "\nvalue = (test-key\n"
        self.response.json.return_value["choices"][0]["message"]["content"] = make_diff(invalid)

        output = self.run_cli("Add example", mode="diff")

        self.assertEqual(self.target.read_text(encoding="utf-8"), INITIAL_CODE)
        self.assertIn("invalid Python syntax", output.call_args.args[0])
        displayed = str(output.call_args_list)
        self.assertNotIn("test-key", displayed)
        self.assertNotIn("Patch preview", displayed)
        self.mock_post.assert_called_once()

    def test_diff_rejects_truncated_reply_without_approval_or_fallback(self):
        self.target.write_text(INITIAL_CODE, encoding="utf-8")
        self.response.json.return_value["choices"][0] = {
            "finish_reason": "length", "message": {"content": make_diff()},
        }

        output = self.run_cli("Add example", mode="diff")

        self.assertEqual(self.target.read_text(encoding="utf-8"), INITIAL_CODE)
        self.assertIn("truncated", output.call_args.args[0])
        self.mock_post.assert_called_once()

    def test_unknown_mode_is_rejected_before_input_or_api_call(self):
        with (
            patch("sys.argv", ["icode", "--model", "test-model", "--mode", "unknown"]),
            patch("builtins.input") as user_input,
            patch("sys.stderr"),
            self.assertRaises(SystemExit) as caught,
        ):
            main()

        self.assertEqual(caught.exception.code, 2)
        user_input.assert_not_called()
        self.mock_post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
