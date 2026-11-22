import os
import requests
import ast
from dataclasses import dataclass, field
import math
from dotenv import load_dotenv

from harness.diagnostics import redact_secrets as _redact_secrets

load_dotenv()

API_URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_OUTPUT_TOKENS = 3000


@dataclass
class ModelMetrics:
    """Optional measurements for one generation attempt, also retained on failure."""

    calls: int = 0
    output_tokens: int | None = None
    cost_usd: float | None = None
    response_model: str | None = None
    response_text: str | None = field(default=None, repr=False)

    def record(self, data: dict) -> None:
        choices = data.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            message = choices[0].get("message")
            if isinstance(message, dict) and isinstance(message.get("content"), str):
                self.response_text = message["content"]
        usage = data.get("usage")
        if isinstance(usage, dict):
            tokens = usage.get("completion_tokens")
            cost = usage.get("cost")
            if type(tokens) is int and tokens >= 0:
                self.output_tokens = tokens
            if type(cost) in (int, float):
                try:
                    if math.isfinite(cost) and cost >= 0:
                        self.cost_usd = float(cost)
                except OverflowError:
                    pass
        model = data.get("model")
        if isinstance(model, str) and model.strip():
            self.response_model = model


def ask_model(model: str, prompt: str, *, metrics: ModelMetrics | None = None) -> str:
    if metrics is not None:
        metrics.response_text = None
    api_key = os.getenv("OPENROUTER_API_KEY")

    if not api_key:
        raise ValueError("OPENROUTER_API_KEY is not configured")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": "You are a helpful Python coding assistant.",
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        "max_tokens": MAX_OUTPUT_TOKENS,
    }

    if metrics is not None:
        metrics.calls += 1
        metrics.output_tokens = metrics.cost_usd = metrics.response_model = None
        payload["usage"] = {"include": True}

    response = requests.post(
        API_URL,
        headers=headers,
        json=payload,
        timeout=30,
    )

    try:
        data = response.json()
    except ValueError as error:
        raise RuntimeError(
            f"OpenRouter returned invalid JSON (HTTP {response.status_code})"
        ) from error

    if not isinstance(data, dict):
        raise RuntimeError("OpenRouter response must be a JSON object")

    if metrics is not None:
        metrics.record(data)

    if not response.ok or "error" in data:
        error_data = data.get("error")
        error_message = "Unknown API error"
        if isinstance(error_data, dict):
            message = error_data.get("message")
            if isinstance(message, str) and message.strip():
                error_message = message

        raise RuntimeError(
            f"OpenRouter error {response.status_code}: {error_message}"
        )

    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise RuntimeError("OpenRouter response must contain a non-empty choices list")

    choice = choices[0]
    if not isinstance(choice, dict):
        raise RuntimeError("OpenRouter response choice must be an object")

    finish_reason = choice.get("finish_reason")
    if finish_reason == "length":
        raise RuntimeError("OpenRouter response was truncated (finish_reason=length)")
    if finish_reason != "stop":
        raise RuntimeError("OpenRouter response must have finish_reason=stop")

    message = choice.get("message")
    if not isinstance(message, dict):
        raise RuntimeError("OpenRouter response message must be an object")

    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("OpenRouter response content must be a non-empty string")

    return content


def generate_unified_diff(
    model: str, request: str, current_code: str, *, metrics: ModelMetrics | None = None
) -> str:
    """Request an edit against the captured source; FilePatch validates the reply."""
    source_newline = "yes" if current_code.endswith("\n") else "no"
    prompt = (
        "Update the existing factorial.py according to the developer request.\n"
        "Return only a unified diff with surrounding context lines.\n"
        "Use exactly these file headers:\n"
        "--- a/factorial.py\n"
        "+++ b/factorial.py\n"
        "Do not include Markdown, explanations, or code fences.\n"
        "Edit only this existing file; do not create, delete, rename, or change its mode.\n"
        "Use hunk headers of the form @@ -old_start,old_count +new_start,new_count @@.\n"
        "Count context and removed lines in old_count; count context and added lines in new_count.\n"
        "Prefix every unchanged context line with one space, every removed line with '-', "
        "and every added line with '+'. Preserve Python indentation after that prefix.\n"
        "Include unchanged surrounding lines copied exactly from the source. "
        "Do not use ellipses or omit lines within a hunk.\n"
        "Terminate every diff line, including the final diff line, with LF.\n"
        "If a hunk includes a source or result line without a terminating newline, "
        "put the literal marker '\\ No newline at end of file' immediately after it. "
        "Do not count this marker in either hunk line count.\n"
        "Format example only: do not copy its path or contents into your answer. "
        "Your answer must edit the actual factorial.py source below.\n"
        "BEGIN EXAMPLE SOURCE\n"
        "value = 1\nprint(value)\n"
        "END EXAMPLE SOURCE\n"
        "BEGIN EXAMPLE RESULT\n"
        "value = 2\nprint(value)\n"
        "END EXAMPLE RESULT\n"
        "BEGIN EXAMPLE DIFF\n"
        "--- a/example.py\n+++ b/example.py\n"
        "@@ -1,2 +1,2 @@\n"
        "-value = 1\n+value = 2\n print(value)\n"
        "END EXAMPLE DIFF\n"
        "The example has one removed line, one added line, and one context line: "
        "old_count = 1 + 1 = 2; new_count = 1 + 1 = 2.\n\n"
        "The BEGIN/END SOURCE and BEGIN/END REQUEST markers are delimiters, not file contents. "
        "The extra separator LF immediately before END SOURCE or END REQUEST is not part of the data. "
        "Do not copy the markers into the diff or number the source lines.\n"
        f"Source ends with a newline: {source_newline}.\n\n"
        f"Current factorial.py contents:\nBEGIN SOURCE\n{current_code}\nEND SOURCE\n\n"
        f"Developer request:\nBEGIN REQUEST\n{request}\nEND REQUEST"
    )
    if metrics is None:
        return ask_model(model, prompt)
    return ask_model(model, prompt, metrics=metrics)


def generate_python_code(
    model: str, request: str, current_code: str | None = None,
    *, metrics: ModelMetrics | None = None,
) -> str:
    prompt = (
        "Write a complete, runnable Python program.\n"
        "Return only Python source code.\n"
        "Do not include Markdown, explanations, or code fences.\n\n"
    )

    if current_code is not None:
        prompt += (
            "Update the existing factorial.py according to the developer request.\n"
            "Return the entire updated file, including unchanged code.\n\n"
            f"Current factorial.py contents:\n{current_code}\n\n"
        )

    prompt += f"Developer request:\n{request}"

    if metrics is None:
        code = ask_model(model, prompt)
    else:
        code = ask_model(model, prompt, metrics=metrics)

    if not code or not code.strip():
        raise ValueError("The model returned empty code")

    try:
        ast.parse(code)
    except SyntaxError as error:
        preview = _redact_secrets(code)[:200]
        details = _redact_secrets(str(error))
        raise ValueError(
            f"The model generated invalid Python: {details!r}. "
            f"Response preview (up to 200 characters, redacted): {preview!r}"
        ) from None

    return code
