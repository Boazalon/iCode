import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from harness.diagnostics import save_edit_diagnostics, save_model_response


class TestDiagnosticCopies(unittest.TestCase):

    def test_saved_copy_preserves_whitespace_line_endings_and_missing_final_newline(self):
        original = "  ```diff\r\n+    value = 'test-key'\r\n```"
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"OPENROUTER_API_KEY": "test-key"}):
                filename = save_model_response(Path(directory), original)

            self.assertEqual((Path(directory) / filename).read_bytes(),
                             original.replace("test-key", "[REDACTED]").encode())
        self.assertEqual(original, "  ```diff\r\n+    value = 'test-key'\r\n```")

    def test_missing_response_does_not_create_a_fake_response_file(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertIsNone(save_model_response(Path(directory), None))
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_flat_diagnostics_redact_request_and_git_error(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"OPENROUTER_API_KEY": "test-key"}):
                save_edit_diagnostics(Path(directory), request="Request test-key",
                                      git_stderr="error: test-key\n", model_calls=1)
            details = json.loads((Path(directory) / "diagnostics.json").read_text())
        self.assertEqual(details, {"request": "Request [REDACTED]",
                                   "git_stderr": "error: [REDACTED]\n", "model_calls": 1})


if __name__ == "__main__":
    unittest.main()
