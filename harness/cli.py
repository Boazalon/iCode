
import argparse
from harness.llm_client import generate_python_code
from harness.workspace import Workspace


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

    try:
        workspace = Workspace(args.workspace)

        try:
            current_code = workspace.read_file("factorial.py")
        except FileNotFoundError:
            current_code = None

        code = generate_python_code(args.model, prompt, current_code=current_code)

        target = workspace.write_file("factorial.py", code)

        print(f"\nGenerated file: {target}")

    except Exception as error:
        print(f"iCode failed: {error}")
        return


if __name__ == "__main__":
    main()
