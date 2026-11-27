"""Redact display/documentation copies without modifying model input or output."""

import json
import os
from pathlib import Path
import re


def redact_secrets(text: str) -> str:
    for key_name in ("OPENROUTER_API_KEY", "RESPAN_API_KEY"):
        api_key = os.getenv(key_name)
        if api_key:
            text = text.replace(api_key, "[REDACTED]")
    text = re.sub(
        r"\b(?:sk-[A-Za-z0-9_-]+|gh[pousr]_[A-Za-z0-9]+|"
        r"github_pat_[A-Za-z0-9_]+|AIza[A-Za-z0-9_-]+)\b",
        "[REDACTED]",
        text,
    )
    return re.sub(r"(?i)\bBearer\s+[^\s\"'`]+", "Bearer [REDACTED]", text)


def _patch_structure_hints(diff: str) -> str:
    """Explain obvious textual omissions in an already rejected patch.

    This is not a patch validator: do not interpret counts, match source, repair
    text or decide whether Git should accept a patch. Never echo supplied lines.
    """
    lines = diff.split("\n")
    hints = []
    if diff and not diff.endswith("\n"):
        hints.append("Missing final LF at the end of the diff. Terminate every diff line, "
                     "including the final line, with LF; this does not add a newline to the source file.")
    hunk = re.compile(r"@@ -[0-9]+(?:,[0-9]+)? \+[0-9]+(?:,[0-9]+)? @@(?:.*)?")
    first = next((i for i, line in enumerate(lines) if hunk.fullmatch(line)), None)
    if first is None:
        return " ".join(hints)
    missing = [header for header in ("--- a/", "+++ b/")
               if not any(line.startswith(header) for line in lines[:first])]
    if missing:
        expected = " and ".join(f"'{header}<path>'" for header in missing)
        hints.append(f"Missing file headers before hunk at diff line {first + 1}: {expected}. "
                     "<path> must match the requested relative path.")
    unprefixed = []
    in_hunk = False
    # split() leaves a terminal empty element for the diff's final LF; that
    # separator is not a hunk line. An actual blank hunk line is still examined.
    end = len(lines) - 1 if diff.endswith("\n") else len(lines)
    for index, line in enumerate(lines[:end], 1):
        if hunk.fullmatch(line):
            in_hunk = True
        elif line.startswith("diff --git "):
            in_hunk = False
        elif in_hunk and line != "\\ No newline at end of file" and not line.startswith((" ", "+", "-")):
            unprefixed.append(index)
    if unprefixed:
        numbers = ", ".join(str(number) for number in unprefixed[:12])
        if len(unprefixed) > 12:
            numbers += " (additional lines omitted)"
        hints.append(f"Missing hunk line prefix at diff lines {numbers}. "
                     "Use one space for unchanged context, '+' for additions, '-' for removals; "
                     "blank hunk lines also need a prefix. Preserve indentation after the prefix.")
    return " ".join(hints)


def patch_failure_reason(error: Exception, stage: str, git_stderr: str | None,
                         *, diff: str | None = None) -> str:
    """Explain a tools-mode failure without exporting arbitrary exception text.

    Git can include source context and private paths even in error lines. Only
    recognized classifications and numeric line positions leave this boundary.
    This affects display/tool results only, never the patch or Git invocation.
    """
    if git_stderr:
        reasons = []
        patterns = (
            (r"error: corrupt patch at line ([0-9]{1,9})", "Git: corrupt patch at diff line {}."),
            (r"error: patch fragment without header at line ([0-9]{1,9}):.*",
             "Git: patch fragment without a file header at diff line {}."),
            (r"error: patch failed: .+:([0-9]{1,9})",
             "Git: patch context does not match at source line {}."),
            (r"error: .+: patch does not apply", "Git: patch does not apply to the captured source."),
            (r"error: No valid patches in input.*", "Git: no valid patch found in the supplied diff."),
            (r"error: .+: No such file or directory", "Git: required patch target is missing."),
            (r"error: .+: (?:Permission denied|Operation not permitted)", "Git: filesystem permission denied."),
        )
        for line in git_stderr.splitlines():
            for pattern, template in patterns:
                match = re.fullmatch(pattern, line)
                if match:
                    reason = template.format(*match.groups())
                    if reason not in reasons:
                        reasons.append(reason)
                    break
            if len(reasons) == 3:
                break
        message = " ".join(reasons) or "Git rejected the patch; unrecognized diagnostic details were omitted."
    elif str(error) in {
        "Patch contains unsupported control characters",
        "Patch must modify only the allowed file using --- a/ headers",
        "Patch must modify only the allowed file using +++ b/ headers",
        "Patch contains an unexpected file target",
        "Only text edits to the existing file are allowed",
        "Patch target must be a relative Python path inside the workspace",
        "Patch target must not use symlinks",
        "Patch target must be an existing file inside the workspace",
        "Patch must preserve the existing regular file",
        "Patched file contains invalid Python syntax; original file unchanged",
        "Git is not available; patch was not applied",
        "Git patch operation timed out; original file is unchanged",
        "Could not replace the file; patch was not applied",
    }:
        message = str(error)
    elif isinstance(error, PermissionError):
        message = "Filesystem permission denied; patch was not applied."
    elif isinstance(error, FileNotFoundError):
        message = "A required file or directory is missing; patch was not applied."
    elif isinstance(error, EOFError):
        message = "Patch approval input is unavailable; patch was not applied."
    else:
        message = {
            "headers": "Patch headers, file operations or control characters failed validation.",
            "source_check": "Patch target or captured source version failed validation; read the file again.",
            "source_recheck": "Patch target or source version failed the final check; read the file again.",
            "temporary_copy": "Could not prepare a temporary copy for patch validation.",
            "git_check": "Git could not validate the supplied patch.",
            "git_apply": "Git could not apply the patch to the temporary copy.",
            "syntax_check": "The patched candidate could not be validated as Python.",
            "permissions": "Could not preserve the source file permissions.",
            "replace": "Could not publish the patched file.",
        }.get(stage, "Patch validation or application failed; unrecognized details were omitted.")
    if diff is not None and stage in {"headers", "git_check", "git_apply"}:
        hints = _patch_structure_hints(diff)
        if hints:
            message = hints + " " + message
    return redact_secrets(message)[:600]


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
