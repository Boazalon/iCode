"""Temporary local patch capture for the approved factorial demo only.

Run from the repository root with its virtualenv Python. The CLI still reads
the user request and every patch approval from the terminal. No prompt injection,
model response repair, automatic approval or telemetry integration is added.
"""

from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import runpy
import sys
import tempfile


RUN_DIRECTORY = Path(__file__).resolve().parent
REPOSITORY = RUN_DIRECTORY.parents[3]
BASELINE_SHA256 = "e4ec8c53b9bea06a2f85105f7a85f6aa9fd184a44b4119755765d932b6810883"


@contextmanager
def capture_patches(approved_workspace: Path, output_parent: Path):
    """Wrap only apply_diff in memory; always delegate the original arguments.

    Capture failures warn without changing the tool result or retrying an edit.
    The M2 redactor handles known secrets, not every possible confidential string.
    Capture folders must remain local and be reviewed before sharing.
    """
    from harness.diagnostics import save_edit_diagnostics, save_model_response
    from harness.tools import WorkspaceTools

    approved = approved_workspace.resolve(strict=True)
    parent = output_parent.resolve(strict=True)
    if parent.is_relative_to(approved):
        raise ValueError("Patch capture must be outside the model workspace")
    session = Path(tempfile.mkdtemp(prefix="patch-capture-", dir=parent))
    original = WorkspaceTools.apply_diff
    sequence = 0

    def captured(tools, path, diff):
        nonlocal sequence
        target = approved / "factorial.py"
        if (tools.workspace.root == approved and path == "factorial.py"
                and isinstance(diff, str) and not target.is_symlink() and target.is_file()):
            sequence += 1
            try:
                # Private, unique directories prevent collisions with old evidence.
                # Restrict file permissions from creation, rather than afterwards.
                previous_umask = os.umask(0o077)
                try:
                    attempt = Path(tempfile.mkdtemp(prefix=f"patch-{sequence:03d}-", dir=session))
                    filename = save_model_response(attempt, diff)
                    saved = (attempt / filename).read_bytes()
                    source = diff.encode("utf-8")
                    status = "exact" if saved == source else "redacted"
                    save_edit_diagnostics(
                        attempt, target="factorial.py", capture_status=status,
                        response_file=filename, original_bytes=len(source), saved_bytes=len(saved),
                        original_sha256=hashlib.sha256(source).hexdigest(),
                        saved_sha256=hashlib.sha256(saved).hexdigest(),
                    )
                finally:
                    os.umask(previous_umask)
                print(f"Local patch capture: {session.name}/{attempt.name} ({status})")
            except Exception:
                # Never display arbitrary exception text, file content or paths.
                print("Capture warning: could not save patch diagnostics; normal validation continues.")
        return original(tools, path, diff)

    WorkspaceTools.apply_diff = captured
    try:
        yield session
    finally:
        WorkspaceTools.apply_diff = original


def main():
    if len(sys.argv) != 1:
        raise SystemExit("This temporary launcher accepts no arguments.")
    # Fix the workspace, target, model and call limit to the approved experiment.
    # Refuse accidental use after an earlier run has already changed the demo.
    workspace = RUN_DIRECTORY / "full"
    target = workspace / "factorial.py"
    if workspace.is_symlink() or target.is_symlink() or not target.is_file():
        raise SystemExit("Approved demo workspace is unavailable or uses a symlink.")
    if hashlib.sha256(target.read_bytes()).hexdigest() != BASELINE_SHA256:
        raise SystemExit("Demo differs from the approved baseline; launcher stopped.")
    if str(REPOSITORY) not in sys.path:
        sys.path.insert(0, str(REPOSITORY))
    previous_argv = sys.argv
    sys.argv = ["harness.cli", "--mode", "tools", "--model", "qwen/qwen3-coder-next",
                "--workspace", str(workspace), "--max-model-calls", "4"]
    try:
        with capture_patches(workspace, RUN_DIRECTORY):
            runpy.run_module("harness.cli", run_name="__main__")
    finally:
        sys.argv = previous_argv


if __name__ == "__main__":
    main()
