import os
import requests
import ast
from dataclasses import dataclass, field
from decimal import Decimal, DecimalException
import math
import re
from dotenv import load_dotenv

from harness.diagnostics import redact_secrets as _redact_secrets
from harness.diff_instructions import unified_diff_instructions
from harness.budget import reported_cost

load_dotenv()

API_URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_OUTPUT_TOKENS = 3000
TOOLS_MAX_OUTPUT_TOKENS = 6000


class OpenRouterAPIError(RuntimeError):
    """The service returned an API/HTTP error."""

    def __init__(self, *args, reason="unknown"):
        super().__init__(*args)
        self.reason = reason if type(reason) is str and reason in (
            "model_unavailable", "tools_unavailable", "provider_unavailable") else "unknown"


def _model_error_reason(error, model) -> str:
    """Classify explicit bounded messages; never return untrusted error text."""
    message = error.get("message") if isinstance(error, dict) else None
    if not isinstance(message, str) or not 0 < len(message) <= 2048:
        return "unknown"
    message = " ".join(message.split())
    suffix = r"\.?(?: to learn more about provider routing, visit: https://openrouter\.ai/docs/[a-z0-9/_-]+\.?)?"
    patterns = {
        "tools_unavailable": [
            r"no endpoints? found that support (?:tool (?:use|calls|calling)|(?:the provided )?tools)",
            r"(?:this model|the selected model) does not support (?:tools|tool calling|function calling)",
        ],
        "provider_unavailable": [
            r"no available (?:model )?providers?",
            r"(?:the )?provider is (?:currently |temporarily )?unavailable",
            r"all providers are (?:currently |temporarily )?unavailable",
        ],
        "model_unavailable": [r"model (?:not found|is unavailable|is not available)"],
    }
    if isinstance(model, str) and 0 < len(model) <= 256:
        identifier = re.escape(model)
        reference = rf"(?-i:{identifier}|'{identifier}'|\"{identifier}\")"
        patterns["model_unavailable"].extend([
            rf"no endpoints? found for (?:model )?{reference}",
            rf"no model found for {reference}",
            rf"model {reference} (?:is unavailable|is not available|was not found|does not exist)",
        ])
        patterns["tools_unavailable"].append(
            rf"model {reference} does not support (?:tools|tool calling|function calling)")
    matches = [reason for reason, forms in patterns.items()
               if any(re.fullmatch(form + suffix, message, flags=re.IGNORECASE) for form in forms)]
    return matches[0] if len(matches) == 1 else "unknown"


class OpenRouterProtocolError(RuntimeError):
    """The response cannot be used as a complete protocol message."""


@dataclass
class ModelMetrics:
    """Optional measurements for one generation attempt, also retained on failure."""

    calls: int = 0
    output_tokens: int | None = None
    cost_usd: float | None = None
    response_model: str | None = None
    response_text: str | None = field(default=None, repr=False)
    prompt_tokens: int | None = None
    capture_exact_cost: bool = False
    exact_cost_usd: Decimal | None = None

    def record(self, data: dict) -> None:
        choices = data.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            message = choices[0].get("message")
            if isinstance(message, dict) and isinstance(message.get("content"), str):
                self.response_text = message["content"]
        usage = data.get("usage")
        if isinstance(usage, dict):
            prompt_tokens = usage.get("prompt_tokens")
            if type(prompt_tokens) is int and prompt_tokens >= 0:
                self.prompt_tokens = prompt_tokens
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


def _request_completion(payload: dict, metrics: ModelMetrics | None) -> dict:
    """Send one bounded HTTP attempt and validate the common response envelope."""
    if metrics is not None:
        metrics.response_text = None
    api_key = os.getenv("OPENROUTER_API_KEY")

    if not api_key:
        raise ValueError("OPENROUTER_API_KEY is not configured")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    if metrics is not None:
        metrics.calls += 1
        metrics.output_tokens = metrics.cost_usd = metrics.response_model = None
        metrics.prompt_tokens = None
        metrics.exact_cost_usd = None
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
        error_type = OpenRouterProtocolError if response.ok else OpenRouterAPIError
        raise error_type(
            f"OpenRouter returned invalid JSON (HTTP {response.status_code})"
        ) from error

    if not isinstance(data, dict):
        error_type = OpenRouterProtocolError if response.ok else OpenRouterAPIError
        raise error_type("OpenRouter response must be a JSON object")

    if metrics is not None:
        metrics.record(data)
        if metrics.capture_exact_cost:
            try:
                # Parse the same cached body, without changing assistant field
                # types or making another HTTP attempt. Legacy users keep floats.
                exact_data = response.json(parse_float=Decimal)
                usage = exact_data.get("usage") if isinstance(exact_data, dict) else None
                metrics.exact_cost_usd = reported_cost(usage.get("cost")) if isinstance(usage, dict) else None
            except (ValueError, DecimalException, OverflowError):
                metrics.exact_cost_usd = None

    if not response.ok or "error" in data:
        error_data = data.get("error")
        error_message = "Unknown API error"
        if isinstance(error_data, dict):
            message = error_data.get("message")
            if isinstance(message, str) and message.strip():
                error_message = message

        raise OpenRouterAPIError(
            f"OpenRouter error {response.status_code}: {error_message}",
            reason=_model_error_reason(error_data, payload.get("model")) if "tools" in payload else "unknown",
        )

    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise OpenRouterProtocolError("OpenRouter response must contain a non-empty choices list")

    choice = choices[0]
    if not isinstance(choice, dict):
        raise OpenRouterProtocolError("OpenRouter response choice must be an object")

    if choice.get("finish_reason") == "length":
        raise OpenRouterProtocolError("OpenRouter response was truncated (finish_reason=length)")
    return choice


def ask_model(model: str, prompt: str, *, metrics: ModelMetrics | None = None) -> str:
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

    choice = _request_completion(payload, metrics)
    if choice.get("finish_reason") != "stop":
        raise OpenRouterProtocolError("OpenRouter response must have finish_reason=stop")

    message = choice.get("message")
    if not isinstance(message, dict):
        raise OpenRouterProtocolError("OpenRouter response message must be an object")

    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise OpenRouterProtocolError("OpenRouter response content must be a non-empty string")

    return content


def ask_model_with_tools(
    model: str, messages: list[dict], tools: list[dict],
    *, metrics: ModelMetrics | None = None,
) -> dict:
    """Return the complete assistant message; never execute tools or manage history.

    Pass caller-owned messages (including tool results) and tool schemas unchanged.
    Tool arguments remain raw strings, even if their JSON is invalid: argument
    decoding and tool-specific validation belong to the future dispatcher.
    Preserve additional assistant fields needed by providers on follow-up calls.
    """
    payload = {
        "model": model,
        "messages": messages,
        "tools": tools,
        "max_tokens": TOOLS_MAX_OUTPUT_TOKENS,
    }
    choice = _request_completion(payload, metrics)
    message = choice.get("message")
    if not isinstance(message, dict) or message.get("role") != "assistant":
        raise OpenRouterProtocolError("OpenRouter response must contain an assistant message")
    if "content" not in message or (
        message["content"] is not None and not isinstance(message["content"], str)
    ):
        raise OpenRouterProtocolError("OpenRouter assistant content must be a string or null")

    calls = message.get("tool_calls")
    if calls is not None and not isinstance(calls, list):
        raise OpenRouterProtocolError("OpenRouter tool_calls must be a list or null")
    seen_ids = set()
    for call in calls or []:
        if not isinstance(call, dict) or call.get("type") != "function":
            raise OpenRouterProtocolError("OpenRouter tool call must be a function object")
        call_id = call.get("id")
        if not isinstance(call_id, str) or not call_id.strip() or call_id in seen_ids:
            raise OpenRouterProtocolError("OpenRouter tool call IDs must be non-empty and unique")
        seen_ids.add(call_id)
        function = call.get("function")
        if not isinstance(function, dict):
            raise OpenRouterProtocolError("OpenRouter tool call function must be an object")
        name = function.get("name")
        if not isinstance(name, str) or not name.strip():
            raise OpenRouterProtocolError("OpenRouter tool call name must be a non-empty string")
        if not isinstance(function.get("arguments"), str):
            raise OpenRouterProtocolError("OpenRouter tool call arguments must be a raw string")

    expected_reason = "tool_calls" if calls else "stop"
    if choice.get("finish_reason") != expected_reason:
        raise OpenRouterProtocolError(f"OpenRouter response must have finish_reason={expected_reason}")
    if not calls and (message["content"] is None or not message["content"].strip()):
        raise OpenRouterProtocolError("OpenRouter final content must be a non-empty string")
    return message


def generate_unified_diff(
    model: str, request: str, current_code: str, *, metrics: ModelMetrics | None = None
) -> str:
    """Request an edit against the captured source; FilePatch validates the reply."""
    source_newline = "yes" if current_code.endswith("\n") else "no"
    prompt = (
        "Update the existing factorial.py according to the developer request.\n"
        + unified_diff_instructions("factorial.py")
        + "The BEGIN/END SOURCE and BEGIN/END REQUEST markers are delimiters, not file contents. "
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
