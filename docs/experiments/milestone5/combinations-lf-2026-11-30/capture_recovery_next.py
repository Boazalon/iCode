"""Private, single-experiment capture; no permanent harness instrumentation.

Importing this module does not start a CLI, load dotenv or contact a service.
Only main() starts the ordinary CLI, when the student explicitly runs it.
"""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[3]
sys.path.insert(0, str(ROOT))

from harness.tools import WorkspaceTools, _normalize_final_diff_lf
from harness.test_integrity import TestBaseline
from harness.workspace import Workspace

ALLOWED_PATHS = {"calculator.py", "factorial.py"}
MAX_ATTEMPTS = 32
MAX_DIFF_BYTES = 128 * 1024
MAX_SOURCE_BYTES = 256 * 1024
MAX_CAPTURE_BYTES = 8 * 1024 * 1024


def _warning():
    try:
        print("Local capture warning: an attempt could not be saved completely; normal validation continues.")
    except Exception:
        pass


def _private_write(path: Path, value: bytes):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as output:
        output.write(value)


@contextmanager
def capture_patches(workspace: Path, parent: Path):
    if workspace.is_symlink() or parent.is_symlink():
        raise ValueError("Capture paths must not be symlinks.")
    approved, parent = workspace.resolve(strict=True), parent.resolve(strict=True)
    if parent.is_relative_to(approved):
        raise ValueError("Capture must stay outside the model workspace.")
    if parent.stat().st_uid != os.getuid() or parent.stat().st_mode & 0o077:
        raise ValueError("Capture parent must be private (mode 700).")
    session = Path(tempfile.mkdtemp(prefix="recovery-capture-", dir=parent))
    original = WorkspaceTools.apply_diff
    sequence = total = 0

    def store(path, value):
        nonlocal total
        if total + len(value) > MAX_CAPTURE_BYTES:
            raise ValueError("Capture budget exhausted.")
        _private_write(path, value)
        total += len(value)

    def captured(tools, path, difference):
        nonlocal sequence
        if (tools.workspace.root != approved or not isinstance(path, str) or path not in ALLOWED_PATHS
                or not isinstance(difference, str)):
            return original(tools, path, difference)
        sequence += 1
        editor = tools._snapshots.get(path)
        attempt = None
        result = None
        try:
            if sequence > MAX_ATTEMPTS:
                raise ValueError("Capture attempt limit.")
            raw = difference.encode("utf-8")
            processed = _normalize_final_diff_lf(difference).encode("utf-8")
            source = editor.original_content if editor is not None else None
            if (len(raw) > MAX_DIFF_BYTES or len(processed) > MAX_DIFF_BYTES
                    or (source is not None and len(source) > MAX_SOURCE_BYTES)):
                raise ValueError("Capture item exceeds limit.")
            # Reserve room before writing; a skipped capture never truncates data.
            if total + len(raw) + len(processed) + (len(source) if source is not None else 0) + 2048 > MAX_CAPTURE_BYTES:
                raise ValueError("Capture budget exhausted.")
            attempt = Path(tempfile.mkdtemp(prefix=f"patch-{sequence:03d}-", dir=session))
            store(attempt / "raw.diff", raw)
            store(attempt / "processed.diff", processed)
            if source is not None:
                store(attempt / "source.snapshot", source)
            metadata = {"sequence": sequence, "path": path, "raw_sha256": hashlib.sha256(raw).hexdigest(),
                        "processed_sha256": hashlib.sha256(processed).hexdigest(),
                        "processed_representation": "derived using the unchanged native terminal-LF normalizer",
                        "source_sha256": hashlib.sha256(source).hexdigest() if source is not None else None,
                        "source_snapshot_available": source is not None, "raw_bytes": len(raw),
                        "source_bytes": len(source) if source is not None else None}
        except Exception:
            _warning()
            attempt = None
        try:
            # Exactly one normal action, with the original unmodified arguments.
            result = original(tools, path, difference)
            return result
        finally:
            if attempt is not None:
                try:
                    stderr = editor.git_stderr if editor is not None else None
                    if isinstance(stderr, str):
                        store(attempt / "git-stderr.txt", stderr.encode("utf-8"))
                    metadata.update(status=result.get("status") if isinstance(result, dict) else "interrupted_or_exception",
                                    code=result.get("code") if isinstance(result, dict) else None,
                                    stage=editor.stage if editor is not None else None)
                    store(attempt / "metadata.json", (json.dumps(metadata, indent=2) + "\n").encode("utf-8"))
                except Exception:
                    _warning()

    WorkspaceTools.apply_diff = captured
    try:
        yield session
    finally:
        WorkspaceTools.apply_diff = original


def check_ready():
    config = json.loads((RUN / "next-recovery-run.json").read_text())
    assert hashlib.sha256((RUN / "request.txt").read_bytes()).hexdigest() == config["request_sha256"], "Request changed."
    for folder in ("baseline", "workspace"):
        directory = RUN / folder
        assert directory.is_dir() and not directory.is_symlink(), "Unsafe experiment directory."
        paths = list(directory.rglob("*"))
        assert not any(path.is_symlink() for path in paths), "Unsafe experiment link."
        files = {path.relative_to(directory).as_posix(): path for path in paths
                 if path.is_file() and "__pycache__" not in path.parts and not path.name.endswith(".pyc")}
        assert files.keys() == config["prepared_files_sha256"].keys(), "Prepared inventory changed."
        assert all(hashlib.sha256(path.read_bytes()).hexdigest() == config["prepared_files_sha256"][name]
                   for name, path in files.items()), "Prepared source/tests changed."
    for name, digest in config["approved_harness_sha256"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, "Approved harness changed."
    baseline = TestBaseline.capture(Workspace(str(RUN / "baseline")))
    baseline.verify(RUN / "workspace")
    return config


def main():
    if len(sys.argv) != 1:
        raise SystemExit("This single-experiment launcher accepts no arguments.")
    config = check_ready()
    previous = sys.argv
    sys.argv = ["harness.cli", "--mode", "tools", "--model", config["model"],
                "--workspace", str(RUN / "workspace"), "--max-model-calls", str(config["max_model_calls"])]
    try:
        with capture_patches(RUN / "workspace", RUN / "logs") as session:
            # Capture has checked the private output directory before any marker
            # write. Never overwrite a completed/aborted trial's marker.
            _private_write(RUN / "logs/recovery-next.started", b"Single prepared recovery experiment started.\n")
            print("Local capture session: " + session.name)
            runpy.run_module("harness.cli", run_name="__main__")
    finally:
        sys.argv = previous


if __name__ == "__main__":
    main()
