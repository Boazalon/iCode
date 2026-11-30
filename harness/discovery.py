"""Read-only, bounded discovery of permitted workspace text using the stdlib."""

from dataclasses import dataclass, field
from itertools import islice
import json
import os
from pathlib import Path
import re
import stat

from harness.diagnostics import redact_secrets
from harness.workspace import Workspace


MAX_ENTRIES = 4096
MAX_DEPTH = 16
MAX_FILE_BYTES = 256 * 1024
MAX_SCAN_BYTES = 2 * 1024 * 1024
MAX_RESULT_BYTES = 12 * 1024
MAX_FILES = 200
MAX_LINES = 200
MAX_MATCHES = 50
MAX_LINE_CHARS = 500
MAX_PATH_CHARS = 240
MAX_QUERY_CHARS = 200

TEXT_SUFFIXES = {".py", ".md", ".rst", ".txt", ".json", ".toml", ".yaml", ".yml", ".ini", ".cfg"}
EXCLUDED_DIRS = {
    "git", "node_modules", "vendor", "vendors", "venv", "env", "site-packages",
    "__pycache__", "build", "dist", "target", "out", "output", "outputs",
    "generated", "htmlcov", "coverage", "logs", "cache", "tmp", "temp",
    "eggs", "__pypackages__",
    "users", "home", "documents", "downloads", "desktop",
    "experiments", "evidence", "baseline", "baselines",
}
_SENSITIVE_NAME = re.compile(
    r"(?:^|[._-])(?:secrets?|credentials?|passwords?|tokens?|private|personal|"
    r"confidential|sensitive|auth|api[_-]?keys?|id_rsa|id_ed25519)(?:[._-]|$)", re.I)
_SENSITIVE_LINE = re.compile(
    r"(?:\b(?:[\w.-]*(?:api[_-]?key|secret|password|passwd|credential|token|"
    r"authorization|cookie)[\w.-]*)\b[\"']?\s*[:=]|"
    r"-----BEGIN (?:[A-Z ]*PRIVATE KEY|CERTIFICATE)-----)", re.I)
_LOCAL_PATH = re.compile(
    r"(?:https?://|file://)[^\s\"'<>]+|"
    r"(?<![\w.])(?:[A-Za-z]:[\\/]|\\\\|~/|/)[^\s\"'<>),;\]}]*")


def filtered_line(text: str) -> str:
    """Filter before clipping so a clipped credential cannot evade redaction."""
    if _SENSITIVE_LINE.search(text):
        return "[REDACTED_SENSITIVE_LINE]"
    text = _LOCAL_PATH.sub("[REDACTED_PATH]", redact_secrets(text))
    return "".join(char if char.isprintable() or char == "\t" else "?" for char in text)


def source_lines(text: str) -> list[str]:
    """Physical Python lines: Unicode separators inside literals are not EOLs."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return lines[:-1] if lines[-1] == "" else lines


def permitted_path(path: str, *, directory: bool = False) -> bool:
    """Mirror the existing canonical/hidden-path rules, with discovery exclusions."""
    if not isinstance(path, str) or not path or len(path) > MAX_PATH_CHARS:
        return False
    relative = Path(path)
    if (relative.is_absolute() or relative.as_posix() != path
            or len(relative.parts) > MAX_DEPTH
            or any(not c.isprintable() or c.isspace() or c in '\\":' for c in path)
            or redact_secrets(path) != path):
        return False
    for part in relative.parts:
        lower = part.casefold()
        if (part.startswith(".") or _SENSITIVE_NAME.search(part)
                or lower in EXCLUDED_DIRS or lower.endswith((".egg-info", ".dist-info"))):
            return False
    if directory:
        return True
    name = relative.name.casefold()
    return (relative.suffix.casefold() in TEXT_SUFFIXES
            and not name.startswith("generated_")
            and not name.endswith(("_generated.py", "_pb2.py", "_pb2_grpc.py"))
            and ".generated." not in name and ".min." not in name
            and name not in {"package-lock.json", "pipfile.lock", "poetry.lock", "uv.lock"})


class DiscoveryError(ValueError):
    """Controlled error codes only; callers never expose OS exception strings."""


@dataclass
class _Scan:
    remaining_entries: int = field(default_factory=lambda: MAX_ENTRIES)
    remaining_bytes: int = field(default_factory=lambda: MAX_SCAN_BYTES)
    truncated: bool = False
    skipped_files: int = 0


@dataclass
class SourceSnapshot:
    """Bounded raw source for local parsing only; never expose in tools/traces."""

    sources: dict[str, str] = field(repr=False)
    truncated: bool
    skipped_files: int


class CodeDiscovery:
    def __init__(self, workspace: Workspace):
        self.workspace = workspace
        self.root = workspace.root

    def _directory(self, parts=()):
        return self.workspace.open_directory(parts)

    def _text(self, path: str, scan: _Scan) -> str:
        if not permitted_path(path):
            raise DiscoveryError("invalid_path")
        relative = Path(path)
        # Containment and symlink rules also apply to directly requested reads.
        target = self.root / relative
        if not target.resolve().is_relative_to(self.root):
            raise DiscoveryError("invalid_path")
        with self._directory(relative.parts[:-1]) as parent:
            descriptor = os.open(relative.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                                 dir_fd=parent)
            with os.fdopen(descriptor, "rb") as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise DiscoveryError("invalid_path")
                limit = min(MAX_FILE_BYTES, scan.remaining_bytes)
                if info.st_size > limit:
                    raise DiscoveryError("file_limit")
                content = stream.read(limit + 1)
        scan.remaining_bytes -= len(content)
        if len(content) > limit:
            raise DiscoveryError("file_limit")
        if b"\0" in content:
            raise DiscoveryError("unsupported_text")
        try:
            return content.decode("utf-8")
        except UnicodeError:
            raise DiscoveryError("unsupported_text") from None

    def _files(self, scan: _Scan, parts=()):
        if scan.remaining_entries <= 0:
            scan.truncated = True
            return
        try:
            with self._directory(parts) as descriptor:
                with os.scandir(descriptor) as iterator:
                    entries = list(islice(iterator, scan.remaining_entries + 1))
                if len(entries) > scan.remaining_entries:
                    entries.pop()
                    scan.truncated = True
                scan.remaining_entries -= len(entries)
                # Inspect while the directory fd backing DirEntry is still open.
                children = [(entry.name, entry.stat(follow_symlinks=False)) for entry in entries]
        except OSError:
            scan.truncated = True
            scan.skipped_files += 1
            return
        for name, info in sorted(children):
            path = "/".join((*parts, name))
            if stat.S_ISDIR(info.st_mode):
                if len(parts) + 1 >= MAX_DEPTH:
                    scan.truncated = True
                elif permitted_path(path, directory=True):
                    yield from self._files(scan, (*parts, name))
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and permitted_path(path):
                yield path

    @staticmethod
    def _append(result: dict, field: str, row, limit: int) -> bool:
        rows = result[field]
        if len(rows) >= limit:
            result["truncated"] = True
            return False
        rows.append(row)
        if len(json.dumps(result, ensure_ascii=True).encode("utf-8")) > MAX_RESULT_BYTES - 128:
            rows.pop()
            result["truncated"] = True
            return False
        return True

    def list_files(self) -> dict:
        result = {"status": "success", "files": [], "truncated": False, "skipped_files": 0}
        scan = _Scan()
        for path in self._files(scan):
            if not self._append(result, "files", path, MAX_FILES):
                break
        result["truncated"] |= scan.truncated
        result["skipped_files"] = scan.skipped_files
        return result

    def python_sources(self) -> SourceSnapshot:
        """Reuse safe M5 reads without the clipping intended for model feedback."""
        scan = _Scan()
        sources = {}
        for path in self._files(scan):
            if Path(path).suffix.casefold() != ".py":
                continue
            if len(sources) >= MAX_FILES or scan.remaining_bytes <= 0:
                scan.truncated = True
                break
            try:
                sources[path] = self._text(path, scan)
            except (DiscoveryError, OSError, ValueError, RuntimeError):
                scan.skipped_files += 1
                scan.truncated = True
        return SourceSnapshot(sources, scan.truncated, scan.skipped_files)

    def read_lines(self, path: str, start_line: int, end_line: int) -> dict:
        if (type(start_line) is not int or type(end_line) is not int
                or start_line < 1 or end_line < start_line or end_line - start_line >= MAX_LINES):
            return {"status": "error", "code": "invalid_arguments",
                    "message": "Use a positive, inclusive line range of at most 200 lines."}
        try:
            content = self._text(path, _Scan())
        except DiscoveryError as error:
            return self._read_error(str(error))
        except (OSError, ValueError, RuntimeError):
            return self._read_error("read_failed")
        result = {"status": "success", "path": path, "lines": [], "truncated": False}
        for number, line in enumerate(source_lines(content), 1):
            if number < start_line:
                continue
            if number > end_line:
                break
            text = filtered_line(line)
            result["truncated"] |= len(text) > MAX_LINE_CHARS
            if not self._append(result, "lines", {"line_number": number, "text": text[:MAX_LINE_CHARS]}, MAX_LINES):
                break
        return result

    @staticmethod
    def _read_error(code: str) -> dict:
        return {"status": "error", "code": code,
                "message": "Could not read a permitted, bounded UTF-8 workspace file without links."}

    def search_text(self, query: str) -> dict:
        if (not isinstance(query, str) or not query or len(query) > MAX_QUERY_CHARS
                or any(not char.isprintable() and char != "\t" for char in query)):
            return {"status": "error", "code": "invalid_arguments",
                    "message": "query must be a non-empty single-line literal of at most 200 characters."}
        result = {"status": "success", "matches": [], "truncated": False, "skipped_files": 0}
        scan = _Scan()
        for path in self._files(scan):
            if scan.remaining_bytes <= 0:
                scan.truncated = True
                break
            try:
                content = self._text(path, scan)
            except (DiscoveryError, OSError, ValueError, RuntimeError):
                scan.skipped_files += 1
                scan.truncated = True
                continue
            for number, line in enumerate(source_lines(content), 1):
                if query not in line:
                    continue
                text = filtered_line(line)
                result["truncated"] |= len(text) > MAX_LINE_CHARS
                if not self._append(result, "matches", {"path": path, "line_number": number,
                                                        "text": text[:MAX_LINE_CHARS]}, MAX_MATCHES):
                    result["skipped_files"] = scan.skipped_files
                    return result
        result["truncated"] |= scan.truncated
        result["skipped_files"] = scan.skipped_files
        return result
