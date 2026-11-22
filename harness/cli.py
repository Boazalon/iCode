
import argparse
from pathlib import Path
import tempfile
from harness.llm_client import ModelMetrics, generate_python_code, generate_unified_diff
from harness.patch_editor import FilePatch
from harness.workspace import Workspace
from harness.diagnostics import redact_secrets, save_model_response, save_edit_diagnostics


APP_NAME = "iCode"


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
        choices=("whole-file", "diff"),
        default="whole-file",
        help="Edit mode (default: whole-file)"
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

    print(f"Welcome to {APP_NAME}!")
    print(f"Selected model: {args.model or 'Not configured'}")
    print(f"Workspace: {args.workspace}")

    if not args.model:
        parser.error("--model is required to contact OpenRouter")

    prompt = input("You > ").strip()

    if not prompt:
        print("No request entered.")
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
