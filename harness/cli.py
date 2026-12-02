
import argparse
from pathlib import Path
import tempfile
from decimal import Decimal, InvalidOperation
from harness.llm_client import ModelMetrics, generate_python_code, generate_unified_diff
from harness.patch_editor import FilePatch
from harness.workspace import Workspace
from harness.diagnostics import redact_secrets, save_model_response, save_edit_diagnostics
from harness.tool_loop import run_tool_loop
from harness.budget import positive_budget


APP_NAME = "iCode"
_MODEL_ERROR_EXPLANATIONS = {
    "model_unavailable": "The selected model is unavailable for this request.",
    "tools_unavailable": "No endpoint supporting tool calls is available for this request.",
    "provider_unavailable": "OpenRouter reported provider unavailability for this request. You can try later or choose another model.",
    "unknown": "The model request failed; no specific cause could be identified safely.",
}


def _positive_int(value: str) -> int:
    try:
        limit = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a positive integer") from None
    if limit < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return limit


def _positive_cost(value: str) -> Decimal:
    try:
        amount = Decimal(value)
    except InvalidOperation:
        raise argparse.ArgumentTypeError("must be a positive finite USD amount") from None
    if not positive_budget(amount):
        raise argparse.ArgumentTypeError("must be a positive finite USD amount")
    return amount


def _show_tool_event(event: dict) -> None:
    if event["event"] in ("requested", "tests_requested"):
        if event["event"] == "tests_requested":
            print("Automatic tests after file creation" if event["tool"] == "create_file"
                  else "Automatic tests after applied diff")
        else:
            print(f"Tool requested: {event['tool']}")
        if "test_command" in event:
            print("Test command: " + " ".join(event["test_command"]))
            print(f"Test suite timeout: {event['test_timeout_seconds']} seconds")
    else:
        detail = f" ({event['code']})" if "code" in event else ""
        displayed = event["status"]
        if displayed == "success":
            displayed = {"apply_diff": "applied", "run_tests": "completed", "create_file": "created"}.get(event["tool"], displayed)
        print(f"Tool result: {event['tool']} -> {displayed}{detail}")
        if "stage" in event:
            print(f"Patch failure stage: {event['stage']}")
            print(f"Patch failure reason: {event['message']}")
        if "tests" in event:
            tests = event["tests"]
            print(f"Test result: {tests['status']}" + (f" ({tests['reason']})" if tests["reason"] else ""))
            if tests["report"] is None:
                print("Tests passed: unavailable; failed: unavailable")
            else:
                counts = tests["counts"]
                failed = sum(counts.get(key, 0) for key in ("failed", "error", "unexpected_success"))
                print(f"Tests passed: {counts.get('passed', 0)}; failed: {failed}; skipped: {counts.get('skipped', 0)}")
                report = tests["report"]
                for row in report["tests"] + report["subtests"]:
                    if row["outcome"] in ("failed", "error", "unexpected_success"):
                        print(f"Failing test: {row['id']!r} ({row['outcome']})")
                        for issue in row["issues"]:
                            print(f"Test error: {issue.get('message', issue['kind'])!r}")
                for issue in report["suite_issues"]:
                    print(f"Test suite issue: {issue.get('message', issue.get('reason', issue['kind']))!r}")
            print(f"Test exit code: {tests['exit_code'] if tests['exit_code'] is not None else 'unavailable'}")


def _tools_mode(args, prompt: str) -> None:
    print(f"Model call limit: {args.max_model_calls}")
    if args.max_cost_usd is not None:
        print(f"Budget USD: {args.max_cost_usd}")
        print("Budget Guard checks the next request; it is not a hard billing cap.")
    try:
        workspace = Workspace(args.workspace)
    except (ValueError, OSError):
        print("iCode failed: Workspace is unavailable.")
        print("Model calls made: 0")
        print("Stop reason: workspace_error")
        print("Patch applied: no")
        print("Patch cancelled: no")
        print("File created: no")
        print("Creation cancelled: no")
        print("Verification: unverified (workspace_error)")
        if args.max_cost_usd is not None:
            print("Reported cost USD: 0; cost coverage: 0/0 attempts")
        return
    budget_options = {"max_cost_usd": args.max_cost_usd} if args.max_cost_usd is not None else {}
    result = run_tool_loop(args.model, prompt, workspace,
                           max_model_calls=args.max_model_calls, on_tool_event=_show_tool_event,
                           **budget_options)
    print(f"Model calls made: {result.model_calls}")
    print(f"Stop reason: {result.stop_reason}")
    if result.stop_reason == "api_error":
        print("Model request error: " + _MODEL_ERROR_EXPLANATIONS.get(
            result.api_error_reason, _MODEL_ERROR_EXPLANATIONS["unknown"]))
        print("Choose another tool-capable model with --model PROVIDER/MODEL and run the CLI again.")
    if args.max_cost_usd is not None:
        qualifier = " (known subtotal; incomplete)" if not result.cost_complete else ""
        print(f"Reported cost USD{qualifier}: {result.accumulated_cost_usd}")
        print(f"Cost coverage: {result.cost_accounted_calls}/{result.model_calls} attempts")
        if result.budget_overrun:
            amount = result.overrun_usd if result.overrun_usd is not None else "positive; exact amount unavailable"
            print(f"Budget overrun USD: {amount}")
        elif result.budget_overrun is None:
            print("Budget overrun USD: unavailable (incomplete cost)")
        if result.stop_reason in ("budget_limit", "cost_unavailable"):
            print("No further model request was sent; final tool results remain in local history.")
    print(f"Patch applied: {'yes' if result.patch_applied else 'no'}")
    print(f"Patch cancelled: {'yes' if result.patch_cancelled else 'no'}")
    print(f"File created: {'yes' if result.file_created else 'no'}")
    print(f"Creation cancelled: {'yes' if result.creation_cancelled else 'no'}")
    print(f"Verification: {result.verification_status}" +
          (f" ({result.verification_reason})" if result.verification_reason else ""))
    if result.test_baseline_error:
        print(f"Test integrity: unverified ({result.test_baseline_error})")
    if result.stop_reason == "call_limit":
        print("Call limit reached; final tool results were retained locally, not sent in another model call.")
    if result.tracing is not None:
        if result.tracing.status == "accepted":
            print(f"Trace accepted by Respan: {result.tracing.trace_id} (dashboard verification pending)")
        else:
            print(f"Tracing warning: {result.tracing.code}; edit outcome is unchanged.")


def main():
    parser = argparse.ArgumentParser(
        prog=APP_NAME.lower(),
        description="iCode - Your personal AI coding assistant"
    )

    parser.add_argument(
        "--model",
        type=str,
        help="OpenRouter model ID"
    )

    parser.add_argument(
        "--mode",
        choices=("whole-file", "diff", "tools"),
        default="whole-file",
        help="Edit mode (default: whole-file)"
    )

    parser.add_argument(
        "--max-model-calls",
        type=_positive_int,
        default=5,
        help="Maximum HTTP attempts in tools mode, including failures (default: 5)"
    )

    parser.add_argument(
        "--max-cost-usd",
        type=_positive_cost,
        help="Optional positive finite reported-cost budget in tools mode; not a hard billing cap"
    )

    parser.add_argument(
        "--diagnostics",
        action="store_true",
        help="Save redacted model output and edit diagnostics in a new workspace subdirectory"
    )

    parser.add_argument(
        "--workspace",
        type=str,
        default="demo_workspace",
        help="Directory where the AI can edit files"
    )

    args = parser.parse_args()

    if args.mode == "tools" and args.diagnostics:
        parser.error("--diagnostics is supported only in whole-file and diff modes")
    if args.max_cost_usd is not None and args.mode != "tools":
        parser.error("--max-cost-usd is supported only in tools mode")

    print(f"Welcome to {APP_NAME}!")
    if args.mode == "tools":
        # Escape terminal control characters and redact credentials in labels.
        print(f"Selected model: {redact_secrets(args.model or 'Not configured')!r}")
        print(f"Workspace: {redact_secrets(args.workspace)!r}")
    else:
        print(f"Selected model: {args.model or 'Not configured'}")
        print(f"Workspace: {args.workspace}")

    if not args.model:
        parser.error("--model is required to contact OpenRouter")

    prompt = input("You > ").strip()

    if not prompt:
        print("No request entered.")
        return

    if args.mode == "tools":
        _tools_mode(args, prompt)
        return

    diagnostics_directory = None
    metrics = None
    editor = None
    stage = "workspace"
    status = "failed"
    failure_message = None
    response_file = None
    try:
        workspace = Workspace(args.workspace)
        if args.diagnostics:
            diagnostics_directory = Path(tempfile.mkdtemp(prefix=".icode-diagnostics-", dir=workspace.root))
            metrics = ModelMetrics()
        generation_options = {"metrics": metrics} if metrics is not None else {}

        if args.mode == "diff":
            stage = "source_capture"
            editor = FilePatch(workspace, "factorial.py")
            current_code = editor.original_content.decode("utf-8")
            stage = "model_response"
            try:
                diff = generate_unified_diff(args.model, prompt, current_code=current_code, **generation_options)
            finally:
                if diagnostics_directory is not None:
                    stage = "response_recording"
                    response_file = save_model_response(diagnostics_directory, metrics.response_text)
                    stage = "model_response"
            stage = "patch"
            status = "applied" if editor.apply(diff) else "cancelled"
            return

        stage = "source_read"
        try:
            current_code = workspace.read_file("factorial.py")
        except FileNotFoundError:
            current_code = None

        stage = "model_response"
        try:
            code = generate_python_code(args.model, prompt, current_code=current_code, **generation_options)
        finally:
            if diagnostics_directory is not None:
                stage = "response_recording"
                response_file = save_model_response(diagnostics_directory, metrics.response_text)
                stage = "model_response"

        stage = "file_write"
        target = workspace.write_file("factorial.py", code)
        status = "applied"

        print(f"\nGenerated file: {target}")

    except Exception as error:
        failure_message = redact_secrets(str(error))
        print(f"iCode failed: {failure_message}")
        return
    finally:
        if diagnostics_directory is not None:
            failure_stage = None
            if failure_message is not None:
                failure_stage = editor.stage if stage == "patch" else stage
            try:
                save_edit_diagnostics(
                    diagnostics_directory, model=args.model, request=prompt, mode=args.mode,
                    edit_status=status, failure_stage=failure_stage,
                    error=failure_message, git_stderr=editor.git_stderr if editor else None,
                    model_response_file=response_file, model_calls=metrics.calls,
                    output_tokens=metrics.output_tokens, cost_usd=metrics.cost_usd,
                    response_model=metrics.response_model,
                )
                print(f"Diagnostics saved: {diagnostics_directory}")
            except OSError:
                print("Could not save edit diagnostics.")


if __name__ == "__main__":
    main()
