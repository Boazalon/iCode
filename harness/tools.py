"""Local, workspace-bound tools; no model calls or conversation management."""

from pathlib import Path
from dataclasses import asdict
import re

from harness.patch_editor import FilePatch
from harness.workspace import Workspace
from harness.diagnostics import patch_failure_reason, redact_secrets
from harness.test_integrity import TestBaseline, TestWriteProtectedError
from harness.docker_test_runner import DockerTestResult, run_demo_tests


TOOL_DEFINITIONS = [
    {"type": "function", "function": {
        "name": "read_file",
        "description": "Read an existing workspace Python file and capture its version before editing.",
        "parameters": {"type": "object", "properties": {"path": {"type": "string"}},
                       "required": ["path"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "apply_diff",
        "description": "Apply a single-file unified diff against a prior read, with preview and user approval.",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}, "diff": {
                "type": "string",
                "description": "Single-file Unified Diff with --- a/path and +++ b/path headers, @@ hunks, "
                               "space/+/- line prefixes, exact source context, and a final LF; "
                               "follow the system format rules and example. No Markdown or code fences.",
            }},
            "required": ["path", "diff"], "additionalProperties": False},
    }},
    {"type": "function", "function": {
        "name": "run_tests",
        "description": "Run the fixed full demo unittest suite in isolated Docker and return its report, output and exit status.",
        "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    }},
]

TOOL_NAMES = ("read_file", "apply_diff", "run_tests")


def _redact_test_feedback(value):
    """Sanitize diagnostic results only, never source reads or patch bytes."""
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, dict):
        return {key: _redact_test_feedback(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_redact_test_feedback(item) for item in value]
    return value


def _error(code: str, message: str, **details) -> dict:
    # Fixed messages avoid exposing source, credentials or absolute paths in errors.
    return {"status": "error", "code": code, "message": message, **details}


def _normalize_final_diff_lf(diff: str) -> str:
    """Finish a recognized hunk line, without interpreting or repairing edits."""
    if not diff or diff.endswith(("\n", "\r")):
        return diff
    last_line = diff.rsplit("\n", 1)[-1]
    if not (last_line.startswith((" ", "+", "-"))
            or last_line == "\\ No newline at end of file"):
        return diff
    if not any(re.fullmatch(r"@@ -[0-9]+(?:,[0-9]+)? \+[0-9]+(?:,[0-9]+)? @@(?:.*)?", line)
               for line in diff.split("\n")):
        return diff
    return diff + "\n"


class WorkspaceTools:
    """Retain read snapshots for one run; successful edits consume their snapshot.

    The caller supplies a trusted Workspace, never a model-controlled root.
    FilePatch remains the authority for file validation and approval. No tool
    argument or public method option can supply an automatic approval callback.
    """

    def __init__(self, workspace: Workspace, *, test_baseline: TestBaseline | None = None):
        self.workspace = workspace
        self.test_baseline = test_baseline
        self._snapshots: dict[str, FilePatch] = {}

    @staticmethod
    def _relative_path(path) -> bool:
        # Reject aliases before snapshot lookup. FilePatch performs the complete
        # file-type, hidden-path, symlink and workspace validation when reading
        # and again before publishing an edit.
        return (
            isinstance(path, str) and bool(path)
            and not Path(path).is_absolute()
            and Path(path).as_posix() == path
            and ".." not in Path(path).parts
        )

    def read_file(self, path: str) -> dict:
        if not self._relative_path(path):
            return _error("invalid_path", "A canonical relative workspace path is required.")
        # A failed re-read must not leave a previously captured version active.
        self._snapshots.pop(path, None)
        try:
            editor = FilePatch(self.workspace, path, protect_tests=True)
            content = editor.original_content.decode("utf-8")
        except UnicodeError:
            return _error("read_failed", "File must contain UTF-8 text.")
        except ValueError:
            return _error("invalid_path", "Target must be an existing permitted workspace Python file without symlinks.")
        except OSError:
            return _error("read_failed", "Could not read the workspace file.")
        self._snapshots[path] = editor
        return {"status": "success", "path": path, "content": content,
                "ends_with_newline": content.endswith("\n")}

    def apply_diff(self, path: str, diff: str) -> dict:
        if not self._relative_path(path):
            return _error("invalid_path", "A canonical relative workspace path is required.")
        if not isinstance(diff, str) or not diff.strip():
            return _error("invalid_arguments", "diff must be a non-empty string.")
        editor = self._snapshots.get(path)
        if editor is None:
            return _error("read_required", "Read this file successfully before applying a diff.")
        normalized = _normalize_final_diff_lf(diff)
        if normalized != diff:
            print("Patch format normalization: added one final LF to the diff; source content was not changed.")
        diff = normalized
        try:
            applied = editor.apply(diff)
        except TestWriteProtectedError:
            return _error("tests_protected", "Demo tests are read-only in tools mode.",
                          stage=editor.stage)
        except (ValueError, RuntimeError, OSError, EOFError) as error:
            if isinstance(error, ValueError) and str(error) == "File changed since it was read; patch was not applied":
                return _error("source_changed", "File changed since it was read; read it again before editing.",
                              stage=editor.stage)
            return _error("patch_failed", patch_failure_reason(error, editor.stage, editor.git_stderr, diff=diff),
                          stage=editor.stage)
        if not applied:
            return {"status": "cancelled", "path": path}
        del self._snapshots[path]
        return {"status": "success", "path": path}

    def run_tests(self) -> dict:
        if self.test_baseline is None:
            tests = DockerTestResult(reason="test_baseline_unavailable")
        else:
            try:
                tests = run_demo_tests(self.workspace, test_baseline=self.test_baseline, announce=False)
            except (OSError, RuntimeError, ValueError):
                tests = DockerTestResult(reason="runner_error")
        result = {"status": "error" if tests.status == "unverified" else "success",
                  "tests": _redact_test_feedback(asdict(tests))}
        if result["status"] == "error":
            result["code"] = tests.reason or "tests_unverified"
        return result

    def execute(self, name: str, arguments: dict) -> dict:
        """Validate a decoded argument object and dispatch only known tools.

        JSON decoding, tool_call_id correlation and history belong to the caller.
        """
        if name not in TOOL_NAMES:
            return _error("unknown_tool", "Only read_file, apply_diff and run_tests are supported.")
        if name == "run_tests":
            if not isinstance(arguments, dict) or arguments:
                return _error("invalid_arguments", "run_tests requires an empty argument object.")
            return self.run_tests()
        fields = {"path"} if name == "read_file" else {"path", "diff"}
        if (not isinstance(arguments, dict) or arguments.keys() != fields
                or any(not isinstance(value, str) for value in arguments.values())):
            return _error("invalid_arguments", "Provide exactly the required string arguments.")
        if name == "read_file":
            return self.read_file(arguments["path"])
        return self.apply_diff(arguments["path"], arguments["diff"])
