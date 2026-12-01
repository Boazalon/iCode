"""One frozen comparison; no service call occurs on import, help or preflight.

Only `run --model ...` starts the existing CLI and can contact OpenRouter/Respan.
No dotenv file is read. Supply credentials through the process environment.
"""

import argparse
from contextlib import ExitStack
from dataclasses import asdict
from decimal import Decimal
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from time import monotonic
from unittest.mock import patch

import requests

with patch("dotenv.load_dotenv"):
    from harness import cli, tool_loop
    from harness.llm_client import ModelMetrics, OpenRouterAPIError, OpenRouterProtocolError

from harness.diagnostics import redact_secrets
from harness.docker_test_runner import PYTHON_IMAGE, run_demo_tests
from harness.semantic import MODEL_CACHE, MODEL_REVISION
from harness.test_integrity import TestBaseline
from harness.tracing import RunTrace
from harness.workspace import Workspace


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "docs/experiments/milestone7/model-comparison-2026-12-01"
MODELS = {"deepseek": "deepseek/deepseek-v3.2", "gpt41mini": "openai/gpt-4.1-mini"}
ACCEPTANCE_ID = "tests.test_acceptance.TestAcceptance.test_new_combinations_input"
PACKAGES = ("requests", "python-dotenv", "sentence-transformers", "torch", "transformers", "numpy", "safetensors", "tokenizers")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root):
    """Hash files without importing workspace code or accepting symlinks."""
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Unsafe or missing experiment directory.")
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("Symlink in experiment inputs.")
        if path.is_file():
            result[path.relative_to(root).as_posix()] = sha256(path)
    return result


def runtime_identity():
    return {"python": sys.version, "packages": {name: version(name) for name in PACKAGES}}


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=True, allow_nan=False)
        stream.write("\n")


def label(value):
    if isinstance(value, str) and len(value) <= 160:
        value = redact_secrets(value)
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ./_:-]*", value):
            return value
    return None


class ObservedMetrics(ModelMetrics):
    """Keep the client's extraction; retain only additional identity labels."""

    def reset_identity(self):
        self.provider = self.generation_id = self.error_code = None

    def record(self, data):
        super().record(data)
        self.provider = label(data.get("provider"))
        self.generation_id = label(data.get("id"))
        error = data.get("error")
        code = error.get("code") if isinstance(error, dict) else None
        self.error_code = code if type(code) is int else label(code)


class Measurements:
    def __init__(self, journal=None, clock=monotonic):
        self.rows = []
        self.errors = []
        self.preflight_outcomes = []
        self.approval_seconds = 0.0
        self.journal, self.clock = journal, clock

    def observe(self, original, *args, **kwargs):
        metrics = kwargs["metrics"]
        before = metrics.calls
        if isinstance(metrics, ObservedMetrics):
            metrics.reset_identity()
        started, outcome = self.clock(), "success"
        try:
            return original(*args, **kwargs)
        except BaseException as error:
            outcome = next((name for kind, name in (
                (KeyboardInterrupt, "user_interrupted"), (requests.Timeout, "timeout"),
                (OpenRouterProtocolError, "protocol_error"), (OpenRouterAPIError, "api_error"),
                (requests.RequestException, "transport_error"), (ValueError, "preflight_error"),
            ) if isinstance(error, kind)), "unexpected_error")
            raise
        finally:
            elapsed = max(0.0, self.clock() - started)
            if metrics.calls == before:
                self.preflight_outcomes.append(outcome)
            else:
                self.record_attempt(before, metrics, outcome, elapsed)

    def record_attempt(self, before, metrics, outcome, elapsed):
        if metrics.calls != before + 1:
            self.errors.append("unexpected_call_delta")
            return
        if any(row["attempt"] == metrics.calls for row in self.rows):
            self.errors.append("duplicate_observation")
            return
        row = {"attempt": metrics.calls, "outcome": outcome, "api_seconds": elapsed,
               "prompt_tokens": metrics.prompt_tokens, "completion_tokens": metrics.output_tokens,
               "cost_usd": str(Decimal(str(metrics.cost_usd))) if metrics.cost_usd is not None else None,
               "response_model": label(metrics.response_model),
               "provider": getattr(metrics, "provider", None),
               "generation_id": getattr(metrics, "generation_id", None),
               "provider_error_code": getattr(metrics, "error_code", None)}
        self.rows.append(row)
        if self.journal is not None:
            try:
                with self.journal.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(row, allow_nan=False) + "\n")
            except OSError:
                # Observation must never repeat or prevent the original action.
                self.errors.append("journal_write_failed")

    def summary(self):
        totals = {}
        for key in ("prompt_tokens", "completion_tokens", "cost_usd"):
            known = [row[key] for row in self.rows if row[key] is not None]
            subtotal = sum((Decimal(value) for value in known), Decimal(0)) if key == "cost_usd" else sum(known)
            if key == "cost_usd":
                subtotal = str(subtotal)
            totals[key] = {"total": subtotal if len(known) == len(self.rows) else "unavailable",
                           "known_subtotal": subtotal, "reported_attempts": len(known),
                           "attempts": len(self.rows)}
        return {"observed_calls": len(self.rows), "totals": totals,
                "api_seconds": sum(row["api_seconds"] for row in self.rows),
                "approval_seconds": self.approval_seconds,
                "measurement_errors": list(self.errors), "preflight_outcomes": self.preflight_outcomes}


def check_ready(key=None):
    config = json.loads((RUN / "experiment.json").read_text())
    if runtime_identity() != config["runtime"]:
        raise ValueError("Prepared Python/package environment changed.")
    for name, expected in config["frozen_files_sha256"].items():
        path = ROOT / name
        if path.is_symlink() or sha256(path) != expected:
            raise ValueError("Frozen experiment input changed: " + name)
    baseline = ROOT / config["baseline"]
    if inventory(baseline) != config["baseline_files_sha256"]:
        raise ValueError("Frozen baseline inventory changed.")
    for name in ([key] if key else MODELS):
        workspace = RUN / "workspaces" / name
        if inventory(workspace) != config["baseline_files_sha256"]:
            raise ValueError("Trial workspace is not pristine: " + name)
        if TestBaseline.capture(Workspace(str(workspace))).digest != config["tests_digest"]:
            raise ValueError("Visible test manifest changed.")
    return config


def verify_model_artifacts(config):
    manifest = json.loads((ROOT / config["embedding_manifest"]).read_text())
    if manifest["revision"] != MODEL_REVISION:
        raise ValueError("Embedding revision changed.")
    snapshot = MODEL_CACHE / "models--sentence-transformers--all-MiniLM-L6-v2/snapshots" / MODEL_REVISION
    for name, expected in manifest["artifacts"].items():
        if sha256(snapshot / name) != expected["sha256"]:
            raise ValueError("Local embedding artifact missing or changed.")
    return {"model_id": manifest["model_id"], "revision": MODEL_REVISION,
            "verified_artifacts": len(manifest["artifacts"]), "inference": "not performed"}


def preflight():
    config = check_ready()
    with patch("requests.sessions.Session.send", side_effect=AssertionError("Offline preflight")):
        model = verify_model_artifacts(config)
        docker = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"],
                                capture_output=True, text=True, check=True, timeout=10)
        trials = {}
        for key in MODELS:
            result = run_demo_tests(Workspace(str(RUN / "workspaces" / key)), announce=False)
            trials[key] = asdict(result)
        ready = all(row["status"] == "failed" and row["counts"] == {"passed": 31, "failed": 13}
                    and row["exit_code"] == 1 and row["cleanup_ok"] for row in trials.values())
        check_ready()
    report = {"ready": ready, "definition_sha256": sha256(RUN / "experiment.json"),
              "docker_server": docker.stdout.strip(), "image": PYTHON_IMAGE,
              "embedding": model, "trials": trials, "real_http": "blocked", "dotenv": "disabled"}
    write_json(RUN / "preflight.json", report)
    print("Offline preflight:", "ready" if ready else "NOT READY")
    for key, row in trials.items():
        print(key, row["status"], row["counts"], row["reason"], "cleanup:", row["cleanup_ok"])
    return 0 if ready else 1


def run_trial(key):
    check_ready(key)
    prepared = json.loads((RUN / "preflight.json").read_text())
    if not prepared["ready"] or prepared["definition_sha256"] != sha256(RUN / "experiment.json"):
        raise ValueError("A matching successful offline preflight is required.")
    verify_model_artifacts(json.loads((RUN / "experiment.json").read_text()))
    destination = RUN / "results" / key
    destination.mkdir(mode=0o700)  # Exclusive: never overwrite/retry a started trial.
    (destination / "attempts.jsonl").touch(mode=0o600, exist_ok=False)
    write_json(destination / "started.json", {"model": MODELS[key], "definition_sha256": sha256(RUN / "experiment.json")})
    measurements = Measurements(destination / "attempts.jsonl")
    original_ask, original_loop, original_input = tool_loop.ask_model_with_tools, cli.run_tool_loop, input
    request = (RUN / "request.txt").read_text().strip()
    captured = {}

    def observed_ask(*args, **kwargs):
        return measurements.observe(original_ask, *args, **kwargs)

    def observed_input(prompt):
        if prompt == "You > ":
            print("You > [frozen M5 request; hash verified]")
            return request
        started = monotonic()
        try:
            return original_input(prompt)
        finally:
            measurements.approval_seconds += monotonic() - started

    def observed_loop(*args, **kwargs):
        trace = RunTrace(args[0], kwargs["max_model_calls"])
        result = original_loop(*args, **kwargs, trace=trace)
        captured.update(model_calls=result.model_calls, stop_reason=result.stop_reason,
                        patch_applied=result.patch_applied, file_created=result.file_created,
                        verification_status=result.verification_status, verification_reason=result.verification_reason,
                        trace_id=trace.trace_id, tracing=asdict(result.tracing) if result.tracing else None,
                        run_seconds=trace.logs[0].get("latency"))
        chats = [row for row in trace.logs if row["log_type"] == "chat"]
        captured["trace_tokens_match"] = len(chats) == len(measurements.rows) and all(
            chat.get("prompt_tokens") == row["prompt_tokens"] and chat.get("completion_tokens") == row["completion_tokens"]
            for chat, row in zip(chats, measurements.rows))
        return result

    args = ["icode", "--mode", "tools", "--model", MODELS[key], "--workspace",
            str(RUN / "workspaces" / key), "--max-model-calls", "12"]
    completed = False
    try:
        with ExitStack() as stack:
            for target, replacement in (("harness.tool_loop.ModelMetrics", ObservedMetrics),
                                        ("harness.tool_loop.ask_model_with_tools", observed_ask),
                                        ("harness.cli.run_tool_loop", observed_loop),
                                        ("builtins.input", observed_input), ("sys.argv", args)):
                stack.enter_context(patch(target, replacement))
            cli.main()
        completed = True
    finally:
        report = {"model": MODELS[key], "completed": completed, **captured, **measurements.summary(),
                  "final_files_sha256": inventory(RUN / "workspaces" / key)}
        report["calls_match"] = report.get("model_calls") == len(measurements.rows)
        write_json(destination / "result.json", report)
        print("Measurements saved outside workspace:", destination.relative_to(ROOT))
    return 0


def evaluate():
    """Only after BOTH trials end; never add held-out tests to model workspaces."""
    reports = {key: json.loads((RUN / "results" / key / "result.json").read_text()) for key in MODELS}
    if not all(row["completed"] for row in reports.values()):
        raise ValueError("Both trials must have stopped normally before evaluation.")
    config = json.loads((RUN / "experiment.json").read_text())
    acceptance = RUN / "held_out/test_acceptance.py"
    if sha256(acceptance) != config["acceptance_sha256"]:
        raise ValueError("Held-out test changed.")
    results = {}
    print("model | visible | acceptance | calls | run_seconds | input_tokens | output_tokens | reported_cost_usd | stop")
    for key in MODELS:
        source = RUN / "workspaces" / key
        original = inventory(source)
        if original != reports[key]["final_files_sha256"]:
            raise ValueError("Delivered trial changed after stop.")
        baseline = TestBaseline.capture(Workspace(str(source)))
        if baseline.digest != config["tests_digest"]:
            raise ValueError("Visible tests changed during the trial.")
        visible = run_demo_tests(Workspace(str(source)), test_baseline=baseline, announce=False)
        with tempfile.TemporaryDirectory(prefix="icode-m7-evaluation-") as temporary:
            copy = Path(temporary) / "demo"
            shutil.copytree(source, copy, ignore=shutil.ignore_patterns(".icode-cache", "__pycache__", "*.pyc"))
            (copy / "tests/test_acceptance.py").write_bytes(acceptance.read_bytes())
            hidden = run_demo_tests(Workspace(str(copy)), announce=False)
        records = hidden.report["tests"] if hidden.report else []
        row = next((row for row in records if row["id"] == ACCEPTANCE_ID), None)
        acceptance_status = row["outcome"] if row and hidden.status in ("passed", "failed") else "unverified"
        results[key] = {"visible": asdict(visible), "with_acceptance": asdict(hidden),
                        "acceptance": acceptance_status, "sources_preserved": inventory(source) == original,
                        "both_sources_changed": all(original.get(name) != config["baseline_files_sha256"][name]
                                                    for name in ("calculator.py", "factorial.py"))}
        totals = reports[key]["totals"]
        print(f"{MODELS[key]} | {visible.status} | {acceptance_status} | {reports[key].get('model_calls')} | "
              f"{reports[key].get('run_seconds')} | {totals['prompt_tokens']['total']} | "
              f"{totals['completion_tokens']['total']} | {totals['cost_usd']['total']} | {reports[key].get('stop_reason')}")
    write_json(RUN / "evaluation.json", results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preflight", help="Offline Docker/hash checks; no inference")
    run = commands.add_parser("run", help="LIVE: start one separately authorized model trial")
    run.add_argument("--model", choices=MODELS.values(), required=True)
    commands.add_parser("evaluate", help="Isolated evaluation only after both saved trial results exist")
    args = parser.parse_args()
    if args.command == "preflight":
        return preflight()
    if args.command == "run":
        return run_trial(next(key for key, model in MODELS.items() if model == args.model))
    evaluate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
