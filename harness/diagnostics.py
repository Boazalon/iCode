"""Redact display/documentation copies without modifying model input or output."""

import json
import os
from pathlib import Path
import re


def redact_secrets(text: str) -> str:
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


def save_model_response(directory: Path, response: str | None) -> str | None:
    """Save only a redacted text copy, preserving whitespace and line endings."""
    if response is None:
        return None
    filename = "model-response.redacted.txt"
    (directory / filename).write_bytes(redact_secrets(response).encode("utf-8"))
    return filename


def save_edit_diagnostics(directory: Path, **fields) -> None:
    """Write a flat record of metadata/errors, never headers or raw API JSON."""
    safe_fields = {
        key: redact_secrets(value) if isinstance(value, str) else value
        for key, value in fields.items()
    }
    (directory / "diagnostics.json").write_text(
        json.dumps(safe_fields, indent=2, ensure_ascii=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
