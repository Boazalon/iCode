import os
import requests
import ast
import re
from dataclasses import dataclass
import math
from dotenv import load_dotenv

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

    def record(self, data: dict) -> None:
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


def _redact_secrets(text: str) -> str:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if api_key:
        text = text.replace(api_key, "[REDACTED]")
    text = re.sub(
        r"\b(?:sk-[A-Za-z0-9_-]+|gh[pousr]_[A-Za-z0-9]+|"
        r"github_pat_[A-Za-z0-9_]+|AIza[A-Za-z0-9_-]+)\b",
        "[REDACTED]",
        text,
    )
    return re.sub(r"(?i)\bBearer\s+[^\s\"'`]+", "Bearer [REDACTED]", text)


def generate_unified_diff(
    model: str, request: str, current_code: str, *, metrics: ModelMetrics | None = None
) -> str:
    """Request an edit against the captured source; FilePatch validates the reply."""
    prompt = (
        "Update the existing factorial.py according to the developer request.\n"
        "Return only a unified diff with surrounding context lines.\n"
        "Use exactly these file headers:\n"
        "--- a/factorial.py\n"
        "+++ b/factorial.py\n"
        "Do not include Markdown, explanations, or code fences.\n\n"
        f"Current factorial.py contents:\n{current_code}\n\n"
        f"Developer request:\n{request}"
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
