"""Milestone 2 experiment. Live use needs separate approval; tests mock API/Docker."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time
import uuid

from harness.llm_client import (
    MAX_OUTPUT_TOKENS, ModelMetrics, _redact_secrets, generate_python_code, generate_unified_diff,
)
from harness.patch_editor import FilePatch
from harness.diagnostics import save_model_response
from harness.workspace import Workspace


PYTHON_IMAGE = (
    "docker.io/library/python@sha256:"
    "9aaa474097d094040649f2162a627c0049b408f52138d980916788d80f04802f"
)
REQUEST = (
    "Add support for --help to factorial.py. When called with --help alone, "
    "print usage information to stdout containing factorial.py and --verbose, "
    "then exit with code 0. Preserve all existing behavior: 5 prints only 120; "
    "5 --verbose prints the multiplication steps followed by 120; negative "
    "input is rejected on stderr with exit code 1. Keep this as one complete "
    "Python file using only the standard library."
)
CHECKS = (("--help",), ("5",), ("5", "--verbose"), ("-3",))
NEGATIVE_ERROR_REQUEST = (
    "Change only the existing CLI error message for negative input in factorial.py. "
    "Keep Argument must be non-negative in the message and additionally include "
    "the entered negative value. For -3, stderr must include -3 and non-negative, "
    "stdout must be empty, and the exit code must remain 1. Preserve all other "
    "behavior: 5 prints only 120; 5 --verbose keeps the same multiplication steps "
    "and result; 0 prints 1. Do not change factorial(n), conditions, control flow, "
    "comments, whitespace, or any other message."
)
NEGATIVE_ERROR_CHECKS = (("-3",), ("5",), ("5", "--verbose"), ("0",))
SCENARIOS = {
    "help": (REQUEST, CHECKS),
    "negative-error": (NEGATIVE_ERROR_REQUEST, NEGATIVE_ERROR_CHECKS),
}


def _docker(*arguments, timeout=10, check=True):
    return subprocess.run(
        ["docker", *arguments], capture_output=True, text=True,
        timeout=timeout, check=check,
    )


def preflight(image: str) -> None:
    """Fail before model calls if the required local tools/image are unavailable."""
    try:
        subprocess.run(["git", "--version"], capture_output=True, check=True, timeout=5)
        _docker("image", "inspect", image, "--format", "{{.Id}}")
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError("Git, Docker Engine, and the local Python image must be available") from error


def _matches(arguments, stdout, stderr, exit_code, *, scenario="help"):
    if scenario == "negative-error":
        if arguments == ("-3",):
            return (exit_code == 1 and not stdout
                    and "non-negative" in stderr.lower() and "-3" in stderr)
        if arguments == ("0",):
            return exit_code == 0 and stdout == "1\n" and not stderr
    if arguments == ("--help",):
        return (exit_code == 0 and not stderr and "usage" in stdout.lower()
                and "factorial.py" in stdout and "--verbose" in stdout)
    if arguments == ("5",):
        return exit_code == 0 and stdout == "120\n" and not stderr
    if arguments == ("5", "--verbose"):
        expected = "1 * 2 = 2\n2 * 3 = 6\n6 * 4 = 24\n24 * 5 = 120\n120\n"
        return exit_code == 0 and stdout == expected and not stderr
    return exit_code == 1 and not stdout and "non-negative" in stderr.lower()


def _docker_case(source: Path, image: str, arguments: tuple[str, ...], *, scenario="help") -> dict:
    name = "icode-comparison-" + uuid.uuid4().hex
    result = {"arguments": list(arguments), "status": "unverified", "reason": None}
    created = False
    try:
        _docker(
            "create", "--name", name, "--network", "none", "--user", "65534:65534",
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges=true",
            "--memory", "128m", "--memory-swap", "128m", "--cpus", "0.5",
            "--pids-limit", "16", "--ulimit", "core=0", "--ulimit", "nofile=64:64",
            "--mount", f"type=bind,source={source.resolve()},target=/demo/factorial.py,readonly",
            "--entrypoint", "/usr/bin/env", image,
            "-i", "PATH=/usr/local/bin:/usr/bin:/bin", "HOME=/tmp",
            "python", "-I", "-B", "/demo/factorial.py", *arguments,
        )
        created = True
        process = _docker("start", "--attach", name, timeout=5, check=False)
        state = json.loads(_docker("inspect", "--format", "{{json .State}}", name).stdout)
        exit_code = state["ExitCode"]
        result["exit_code"] = exit_code
        if state.get("Running") or state.get("OOMKilled"):
            result["reason"] = "Container did not finish normally"
        else:
            passed = _matches(arguments, process.stdout, process.stderr, exit_code, scenario=scenario)
            result.update(status="passed" if passed else "failed",
                          reason=None if passed else "Output or exit code did not match the check")
    except subprocess.TimeoutExpired:
        result["reason"] = "Docker operation timed out (execution limit: 5 seconds)"
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        result["reason"] = "Docker check could not run or return a valid exit status"
    finally:
        try:
            cleanup = _docker("rm", "--force", name, check=False)
            if created and cleanup.returncode != 0:
                result.update(status="unverified", reason="Temporary container cleanup failed")
        except (OSError, subprocess.SubprocessError):
            result.update(status="unverified", reason="Temporary container cleanup failed")
    return result


def run_behavior_tests(workspace: Workspace, image: str, *, scenario="help") -> dict:
    """Use the same checks for both formats; never execute source on the host."""
    _, arguments = SCENARIOS[scenario]
    checks = [_docker_case(workspace.root / "factorial.py", image, args, scenario=scenario)
              for args in arguments]
    if any(item["status"] == "unverified" for item in checks):
        status = "unverified"
    else:
        status = "passed" if all(item["status"] == "passed" for item in checks) else "failed"
    return {"status": status, "checks": checks}


def _save_report(path: Path, report: dict) -> None:
    path.write_text(json.dumps(report, indent=2, ensure_ascii=True, allow_nan=False) + "\n",
                    encoding="utf-8")


def run_comparison(model: str, source_workspace: Workspace, output_root: Path,
                   *, image: str = PYTHON_IMAGE, scenario: str = "help") -> tuple[dict, Path]:
    """One attempt per format; original source and previous experiment runs are preserved."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.:-]+", model) or model.startswith("openrouter/"):
        raise ValueError("Choose a specific model ID, not an OpenRouter router")
    if scenario not in SCENARIOS:
        raise ValueError("Unknown comparison scenario")
    request, check_arguments = SCENARIOS[scenario]
    baseline = FilePatch(source_workspace, "factorial.py").original_content
    source = baseline.decode("utf-8")
    if "\r" in source:
        raise ValueError("This experiment currently requires LF source line endings")
    preflight(image)
    output_root.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="run-", dir=output_root)).resolve()
    (directory / "baseline.txt").write_bytes(baseline)
    workspaces = {}
    for mode in ("whole-file", "diff"):
        target = directory / mode
        target.mkdir()
        (target / "factorial.py").write_bytes(baseline)
        workspaces[mode] = Workspace(str(target))

    report = {
        "requested_model": model, "scenario": scenario, "request": request,
        "baseline_sha256": hashlib.sha256(baseline).hexdigest(),
        "image": image, "check_arguments": [list(args) for args in check_arguments],
        "max_model_calls": 2, "max_tokens_per_call": MAX_OUTPUT_TOKENS, "retries": 0,
        "timing_scope": "generation through edit validation/write; excludes approval wait and Docker tests",
        "total_timing_scope": "edit plus Docker checks; excludes human approval wait; retries: 0",
        "complete": False, "reported_models_match": "unavailable", "rows": [],
    }
    report_path = directory / "report.json"
    _save_report(report_path, report)
    for mode, workspace in workspaces.items():
        metrics = ModelMetrics()
        approval_seconds = 0.0

        def confirm(prompt):
            nonlocal approval_seconds
            before = time.perf_counter()
            try:
                return input(prompt)
            finally:
                approval_seconds += time.perf_counter() - before

        started = time.perf_counter()
        edit_status, error = "failed", None
        editor = None
        stage = "source_capture"
        failure_stage = None
        response_file = None
        try:
            if mode == "diff":
                editor = FilePatch(workspace, "factorial.py")
            stage = "model_response"
            try:
                if mode == "whole-file":
                    reply = generate_python_code(model, request, current_code=source, metrics=metrics)
                else:
                    reply = generate_unified_diff(
                        model, request, current_code=editor.original_content.decode("utf-8"), metrics=metrics,
                    )
            finally:
                stage = "response_recording"
                response_file = save_model_response(workspace.root, metrics.response_text)
                stage = "model_response"
            if mode == "whole-file":
                stage = "file_write"
                workspace.write_file("factorial.py", reply)
                edit_status = "applied"
            else:
                stage = "patch"
                edit_status = "applied" if editor.apply(reply, confirm=confirm) else "cancelled"
        except Exception as failure:
            error = _redact_secrets(str(failure))[:1000]
            failure_stage = editor.stage if stage == "patch" else stage
        elapsed = max(0.0, time.perf_counter() - started - approval_seconds)
        test_started = time.perf_counter()
        try:
            behavior = run_behavior_tests(workspace, image, scenario=scenario)
        except Exception as failure:
            behavior = {"status": "unverified", "checks": [],
                        "reason": _redact_secrets(str(failure))[:1000]}
        test_elapsed = time.perf_counter() - test_started
        row = {
            "mode": mode, "edit_status": edit_status, "error": error,
            "failure_stage": failure_stage,
            "git_stderr": _redact_secrets(editor.git_stderr) if editor and editor.git_stderr else None,
            "model_response_file": f"{mode}/{response_file}" if response_file else None,
            "test_result": behavior["status"], "checks": behavior,
            "success": edit_status == "applied" and behavior["status"] == "passed",
            "model_calls": metrics.calls, "retries": 0,
            "output_tokens": metrics.output_tokens if metrics.output_tokens is not None else "unavailable",
            "cost_usd": metrics.cost_usd if metrics.cost_usd is not None else "unavailable",
            "response_model": _redact_secrets(metrics.response_model) if metrics.response_model else "unavailable",
            "elapsed_seconds": elapsed, "approval_wait_seconds": approval_seconds,
            "test_elapsed_seconds": test_elapsed,
            "total_elapsed_seconds": elapsed + test_elapsed,
        }
        report["rows"].append(row)
        _save_report(report_path, report)

    models = [row["response_model"] for row in report["rows"]]
    if "unavailable" not in models:
        report["reported_models_match"] = models[0] == models[1]
    report["complete"] = True
    _save_report(report_path, report)
    return report, directory


def main() -> int:
    parser = argparse.ArgumentParser(description="iCode Milestone 2 whole-file versus diff experiment")
    parser.add_argument("--model", required=True, help="Specific OpenRouter model ID, not openrouter/free")
    parser.add_argument("--workspace", default="demo_workspace", help="Original demo directory (read only)")
    parser.add_argument("--scenario", choices=tuple(SCENARIOS), default="help",
                        help="Comparison scenario (default: help)")
    args = parser.parse_args()
    repository = Path(__file__).resolve().parents[1]
    print("Model call limit: 2 total, one per format; retries: 0")
    try:
        report, directory = run_comparison(
            args.model, Workspace(args.workspace), repository / "docs/experiments/milestone2",
            scenario=args.scenario,
        )
    except Exception as error:
        print(f"Experiment could not start: {_redact_secrets(str(error))!r}")
        return 1
    print("mode | edit | test | output_tokens | elapsed_seconds | total_elapsed_seconds | cost_usd")
    for row in report["rows"]:
        print(f'{row["mode"]} | {row["edit_status"]} | {row["test_result"]} | '
              f'{row["output_tokens"]} | {row["elapsed_seconds"]:.3f} | '
              f'{row["total_elapsed_seconds"]:.3f} | {row["cost_usd"]}')
        if row["error"]:
            print(f'  Reason: {row["error"]!r}')
    print(f'Reported model identities match: {report["reported_models_match"]}')
    print(f"Saved experiment: {directory}")
    return 0 if all(row["success"] for row in report["rows"]) and report["reported_models_match"] is True else 1


if __name__ == "__main__":
    raise SystemExit(main())
