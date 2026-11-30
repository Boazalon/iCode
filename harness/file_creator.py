"""Create approved Python sources exclusively; never edit or execute a target."""

import ast
import os
from pathlib import Path

from harness.diagnostics import redact_secrets
from harness.discovery import MAX_FILE_BYTES, permitted_path
from harness.test_integrity import is_test_path, TestBaseline, TestIntegrityError
from harness.workspace import Workspace


def _error(code: str, message: str) -> dict:
    return {"status": "error", "code": code, "message": message}


def _require_absent(parent: int, name: str) -> None:
    try:
        os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise FileExistsError


def _write_new(parent: int, name: str, content: bytes) -> None:
    # O_EXCL is the no-overwrite authority, not the earlier absence check.
    descriptor = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=parent)
    identity = os.fstat(descriptor)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
    except BaseException:
        # A failed write must not delete a different file installed concurrently.
        try:
            current = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if (current.st_dev, current.st_ino) == (identity.st_dev, identity.st_ino):
                os.unlink(name, dir_fd=parent)
        except FileNotFoundError:
            pass
        except OSError:
            raise RuntimeError("creation_cleanup_failed") from None
        raise


def create_file(workspace: Workspace, path: str, content: str,
                *, test_baseline: TestBaseline | None = None) -> dict:
    """Validate, preview, approve, recheck and exclusively create one source file."""
    if not isinstance(path, str) or not isinstance(content, str):
        return _error("invalid_arguments", "path and content must be strings.")
    if is_test_path(path):
        return _error("tests_protected", "Demo tests are read-only in tools mode.")
    if not permitted_path(path) or Path(path).suffix != ".py":
        return _error("invalid_path", "Use a permitted relative Python path in an existing workspace directory.")
    if len(content) > MAX_FILE_BYTES:
        return _error("content_limit", "New source must not exceed 256 KiB of UTF-8.")
    try:
        encoded = content.encode("utf-8")
    except UnicodeError:
        return _error("invalid_arguments", "content must be valid UTF-8 text.")
    if len(encoded) > MAX_FILE_BYTES:
        return _error("content_limit", "New source must not exceed 256 KiB of UTF-8.")
    if any(not char.isprintable() and char not in "\n\r\t" for char in content):
        return _error("invalid_arguments", "Source contains unsupported control characters.")
    try:
        ast.parse(encoded, filename="<new source>")
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return _error("invalid_python", "New source must contain valid Python syntax.")
    relative = Path(path)
    try:
        with workspace.open_directory(relative.parts[:-1]) as parent:
            _require_absent(parent, relative.name)
        print(f"New file preview for {path}:\n{redact_secrets(content)}")
        if input("Create this file? [y/N] ").strip().lower() not in {"y", "yes"}:
            print("File creation cancelled.")
            return {"status": "cancelled", "path": path}
        # Approval can take arbitrarily long; do not reuse unchecked path state.
        if test_baseline is not None:
            test_baseline.verify(workspace.root)
        with workspace.open_directory(relative.parts[:-1]) as parent:
            _write_new(parent, relative.name, encoded)
    except TestIntegrityError:
        return _error("tests_changed", "Demo tests changed; this file was not created.")
    except FileExistsError:
        return _error("file_exists", "Target already exists; no file was overwritten.")
    except EOFError:
        return _error("approval_unavailable", "File creation approval input is unavailable.")
    except RuntimeError:
        return _error("creation_cleanup_failed", "Creation did not complete; inspect the workspace before retrying.")
    except (OSError, ValueError):
        return _error("create_failed", "Could not create a new source in a permitted existing workspace directory.")
    print(f"File created: {path}")
    return {"status": "success", "path": path}
