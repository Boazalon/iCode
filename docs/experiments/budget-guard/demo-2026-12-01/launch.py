"""One-use manual Budget Guard demonstration; importing does not start a run."""

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

from dotenv import dotenv_values


RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[3]


def main():
    if len(sys.argv) != 1 or Path.cwd().resolve() != ROOT:
        raise SystemExit("Run this fixed demonstration from the repository root without arguments.")
    config = json.loads((RUN / "manifest.json").read_text())
    workspace = RUN / "workspace"
    paths = list(workspace.rglob("*"))
    if workspace.is_symlink() or any(path.is_symlink() for path in paths):
        raise SystemExit("Unsafe demonstration workspace; no run started.")
    actual = {path.relative_to(workspace).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in paths if path.is_file()}
    if actual != config["workspace_files_sha256"]:
        raise SystemExit("Demonstration workspace changed; no run started.")
    request_bytes = (RUN / "request.txt").read_bytes()
    if hashlib.sha256(request_bytes).hexdigest() != config["request_sha256"]:
        raise SystemExit("Demonstration request changed; no run started.")

    # No shell evaluation/interpolation and no printing of configured secrets.
    settings = dotenv_values(ROOT / ".env", interpolate=False)
    for name in ("OPENROUTER_API_KEY", "RESPAN_API_KEY"):
        value = os.environ.get(name) or settings.get(name)
        if not value or not value.strip():
            raise SystemExit("Missing " + name + "; no run started.")
        os.environ[name] = value
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    sys.path.insert(0, str(ROOT))
    from harness.cli import main as icode
    from harness.diagnostics import redact_secrets

    class RedactedTee:
        def __init__(self, terminal, evidence):
            self.terminal, self.evidence = terminal, evidence

        def write(self, text):
            safe = redact_secrets(text)
            self.terminal.write(safe)
            self.evidence.write(safe)
            self.flush()
            return len(text)

        def flush(self):
            self.terminal.flush()
            self.evidence.flush()

        def __getattr__(self, name):
            return getattr(self.terminal, name)

    original_input = input
    def demo_input(prompt):
        if prompt == "You > ":
            request = request_bytes.decode("utf-8").strip()
            print(prompt + request)
            return request
        return original_input(prompt)  # Edits still require the student's approval.

    arguments = ["icode", "--mode", "tools", "--model", config["model"],
                 "--workspace", workspace.relative_to(ROOT).as_posix(),
                 "--max-model-calls", str(config["max_model_calls"]),
                 "--max-cost-usd", config["max_cost_usd"]]
    # Exclusive log creation is also the one-use start marker. Never overwrite it.
    descriptor = os.open(RUN / "terminal.redacted.txt", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as evidence:
        with redirect_stdout(RedactedTee(sys.stdout, evidence)), redirect_stderr(RedactedTee(sys.stderr, evidence)):
            with patch("builtins.input", demo_input), patch("sys.argv", arguments):
                icode()


if __name__ == "__main__":
    main()
