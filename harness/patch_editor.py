import ast
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from collections.abc import Callable

from harness.workspace import Workspace
from harness.diagnostics import redact_secrets
from harness.test_integrity import TestWriteProtectedError, is_test_path


class FilePatch:
    """Capture a source version, then preview and apply an approved single-file diff."""

    def __init__(self, workspace: Workspace, filename: str, *, protect_tests: bool = False):
        self.workspace = workspace
        self.filename = filename
        self.protect_tests = protect_tests
        self.stage = "source_capture"
        self.git_stderr: str | None = None
        target = self._target()
        self.original_content = target.read_bytes()
        self._mode = stat.S_IMODE(target.stat().st_mode)

    def _target(self) -> Path:
        relative = Path(self.filename)
        if (
            relative.is_absolute()
            or relative.as_posix() != self.filename
            or any(part.startswith(".") for part in relative.parts)
            or any(character.isspace() or character in '\\"\x00' for character in self.filename)
            or relative.suffix != ".py"
        ):
            raise ValueError("Patch target must be a relative Python path inside the workspace")

        target = self.workspace.root / relative
        current = self.workspace.root
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise ValueError("Patch target must not use symlinks")
        if not target.resolve().is_relative_to(self.workspace.root) or not target.is_file():
            raise ValueError("Patch target must be an existing file inside the workspace")
        return target

    def _check_current(self) -> Path:
        target = self._target()
        if target.read_bytes() != self.original_content:
            raise ValueError("File changed since it was read; patch was not applied")
        return target

    def _check_test_write(self) -> None:
        if self.protect_tests and is_test_path(self.filename):
            self.stage = "write_protection"
            raise TestWriteProtectedError("Demo tests are read-only in tools mode.")

    def _validate_headers(self, diff: str) -> None:
        if any(not character.isprintable() and character not in "\n\t" for character in diff):
            raise ValueError("Patch contains unsupported control characters")
        lines = diff.splitlines()
        if [line for line in lines if line.startswith("--- ")] != [f"--- a/{self.filename}"]:
            raise ValueError("Patch must modify only the allowed file using --- a/ headers")
        if [line for line in lines if line.startswith("+++ ")] != [f"+++ b/{self.filename}"]:
            raise ValueError("Patch must modify only the allowed file using +++ b/ headers")
        git_headers = [line for line in lines if line.startswith("diff --git ")]
        if git_headers and git_headers != [f"diff --git a/{self.filename} b/{self.filename}"]:
            raise ValueError("Patch contains an unexpected file target")
        forbidden = (
            "rename from ", "rename to ", "copy from ", "copy to ",
            "new file mode ", "deleted file mode ", "old mode ", "new mode ",
            "GIT binary patch", "Binary files ",
        )
        if any(line.startswith(forbidden) for line in lines):
            raise ValueError("Only text edits to the existing file are allowed")

    def _git_apply(self, directory: Path, diff: str, *, check: bool) -> None:
        arguments = ["git", "apply", "-p1", "--recount"]
        if check:
            arguments.append("--check")
        environment = {
            "PATH": os.environ.get("PATH", os.defpath),
            "GIT_CEILING_DIRECTORIES": str(directory.parent),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "LC_ALL": "C",
        }
        try:
            result = subprocess.run(
                arguments, input=diff, text=True, capture_output=True,
                cwd=directory, env=environment, timeout=5,
            )
        except FileNotFoundError as error:
            raise RuntimeError("Git is not available; patch was not applied") from error
        except subprocess.TimeoutExpired as error:
            raise RuntimeError("Git patch operation timed out; original file is unchanged") from error
        if result.returncode != 0:
            self.git_stderr = result.stderr
            reason = redact_secrets(result.stderr.strip() or "Git rejected the patch")[:500]
            raise ValueError(f"Patch cannot be applied: {reason!r}")

    def apply(self, diff: str, *, confirm: Callable[[str], str] | None = None) -> bool:
        """Show the diff, validate a temporary copy, and ask before replacing the source."""
        self.git_stderr = None
        self._check_test_write()
        self.stage = "headers"
        self._validate_headers(diff)
        self.stage = "source_check"
        target = self._check_current()

        self.stage = "temporary_copy"
        with tempfile.TemporaryDirectory(prefix=".icode-patch-", dir=target.parent) as temporary:
            directory = Path(temporary).resolve()
            candidate = directory / self.filename
            candidate.parent.mkdir(parents=True, exist_ok=True)
            candidate.write_bytes(self.original_content)
            self.stage = "git_check"
            self._git_apply(directory, diff, check=True)
            self.stage = "git_apply"
            self._git_apply(directory, diff, check=False)
            self.stage = "candidate_check"
            if candidate.is_symlink() or not candidate.is_file():
                raise ValueError("Patch must preserve the existing regular file")

            self.stage = "syntax_check"
            try:
                ast.parse(candidate.read_bytes())
            except SyntaxError:
                raise ValueError(
                    "Patched file contains invalid Python syntax; original file unchanged"
                ) from None

            self.stage = "approval"
            print(f"Patch preview for {self.filename}:\n{redact_secrets(diff)}")
            answer = (confirm or input)("Apply this patch? [y/N] ")
            if answer.strip().lower() not in {"y", "yes"}:
                print("Patch cancelled; original file unchanged.")
                self.stage = "cancelled"
                return False

            self.stage = "permissions"
            os.chmod(candidate, self._mode)
            self.stage = "source_recheck"
            target = self._check_current()
            self._check_test_write()
            self.stage = "replace"
            try:
                os.replace(candidate, target)
            except OSError as error:
                raise RuntimeError("Could not replace the file; patch was not applied") from error

        self.stage = "complete"
        print(f"Patch applied: {self.filename}")
        return True
