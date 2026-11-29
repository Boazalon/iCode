"""Fixed manifests and a write guard for visible demo tests, not a permissions system."""

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import stat

from harness.workspace import Workspace


MAX_TEST_FILES = 512
MAX_TEST_BYTES = 8 * 1024 * 1024


class TestWriteProtectedError(ValueError):
    """A tools-mode patch attempted to write inside the reserved tests tree."""


class TestIntegrityError(RuntimeError):
    """Controlled reason codes only; never include file contents or OS diagnostics."""


def is_test_path(filename: str) -> bool:
    """Called after canonical path validation; reserve case variants on every OS."""
    parts = Path(filename).parts
    return bool(parts) and parts[0].casefold() == "tests"


def _manifest(root: Path) -> tuple[tuple[str, str], ...]:
    root = root.resolve()
    tests = root / "tests"
    entries = []
    total = 0

    def visit(directory):
        nonlocal total
        for source in sorted(directory.iterdir()):
            mode = source.lstat().st_mode
            if stat.S_ISLNK(mode):
                raise TestIntegrityError("unsafe_tests")
            # Caches are never copied into the test environment.
            if ((stat.S_ISDIR(mode) and source.name == "__pycache__")
                    or (stat.S_ISREG(mode) and source.suffix == ".pyc")):
                continue
            if source.name.startswith("."):
                raise TestIntegrityError("unsafe_tests")
            if not source.resolve().is_relative_to(tests):
                raise TestIntegrityError("unsafe_tests")
            if stat.S_ISDIR(mode):
                visit(source)
                continue
            if not stat.S_ISREG(mode):
                raise TestIntegrityError("unsafe_tests")
            if len(entries) >= MAX_TEST_FILES:
                raise TestIntegrityError("test_manifest_limit")
            digest = hashlib.sha256()
            with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    raise TestIntegrityError("unsafe_tests")
                while chunk := stream.read(min(65536, MAX_TEST_BYTES - total + 1)):
                    total += len(chunk)
                    if total > MAX_TEST_BYTES:
                        raise TestIntegrityError("test_manifest_limit")
                    digest.update(chunk)
            entries.append((source.relative_to(root).as_posix(), digest.hexdigest()))

    try:
        if tests.is_symlink():
            raise TestIntegrityError("unsafe_tests")
        if not tests.is_dir():
            raise TestIntegrityError("missing_tests_directory")
        visit(tests)
    except OSError:
        raise TestIntegrityError("tests_unreadable") from None
    return tuple(sorted(entries))


@dataclass(frozen=True)
class TestBaseline:
    """Capture once, then reuse verify() on originals and Docker input copies.

    Paths, helpers and fixtures are part of the contract, not just test_*.py.
    This object never refreshes itself or restores files.
    """

    entries: tuple[tuple[str, str], ...]

    @classmethod
    def capture(cls, workspace: Workspace):
        return cls(_manifest(workspace.root))

    @property
    def digest(self):
        return hashlib.sha256(json.dumps(self.entries, ensure_ascii=True).encode()).hexdigest()

    def verify(self, root: Path) -> None:
        try:
            if _manifest(root) != self.entries:
                raise TestIntegrityError("tests_changed")
        except TestIntegrityError:
            raise TestIntegrityError("tests_changed") from None
