"""Bounded, source-aware feedback; never validate, rewrite or apply a patch."""

import hashlib
import json
import re

from harness.diagnostics import redact_secrets


MAX_CONTEXT_LINES = 11
MAX_CONTEXT_JSON_BYTES = 4096
MAX_RECOVERY_JSON_BYTES = 8192


def _lf_lines(content: bytes) -> list[bytes]:
    """Physical Git lines, retaining every byte including CR and final-LF state."""
    parts = content.split(b"\n")
    return [part + b"\n" for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def _context(content: bytes, path: str, stage: str, stderr) -> dict:
    if stage not in {"git_check", "git_apply"} or not isinstance(stderr, str):
        return {}
    match = re.search(r"(?m)^error: patch failed: " + re.escape(path) + r":([0-9]{1,9})$", stderr)
    if match is None:
        return {}
    reported = int(match.group(1))
    lines = _lf_lines(content)
    if not lines:
        return {"context_omitted": "empty_source"}
    anchor = min(max(reported - 1, 0), len(lines) - 1)
    for radius in range(MAX_CONTEXT_LINES // 2, -1, -1):
        start, end = max(0, anchor - radius), min(len(lines), anchor + radius + 1)
        text = b"".join(lines[start:end]).decode("utf-8")
        if redact_secrets(text) != text:
            # Do not publish altered text as an exact snapshot excerpt.
            return {"context_omitted": "sensitive_content"}
        excerpt = {"start_line": start + 1, "end_line": end, "text": text,
                   "includes_eof": end == len(lines), "git_reported_hunk_line": reported}
        if len(json.dumps(excerpt, ensure_ascii=True).encode("utf-8")) <= MAX_CONTEXT_JSON_BYTES:
            return {"source_context": excerpt}
    return {"context_omitted": "line_exceeds_limit"}


def rejection_feedback(editor, path: str, *, source_changed: bool = False, tests_protected: bool = False) -> dict:
    """Inspect the captured version and verify freshness before returning source.

    FilePatch remains the source/path validator. A check-time match is not a
    promise that an external process cannot change the file after this function.
    """
    content = editor.original_content
    result = {"applied": False, "source_version": "sha256:" + hashlib.sha256(content).hexdigest()}
    state = "changed" if source_changed else "matches_snapshot_at_check"
    if not source_changed:
        try:
            editor._check_current()
        except ValueError as error:
            state = "changed" if str(error) == "File changed since it was read; patch was not applied" else "unavailable"
        except (OSError, RuntimeError):
            state = "unavailable"
    result.update(source_state=state, requires_read_file=state != "matches_snapshot_at_check")
    if result["requires_read_file"]:
        result["instruction"] = (
            "No change was applied by this call. The old snapshot is not current or cannot be verified. "
            "Call read_file again before apply_diff; do not repair against the old snapshot.")
        return result
    result["source_eof"] = {"ends_with_lf": content.endswith(b"\n"),
                            "ends_with_crlf": content.endswith(b"\r\n"),
                            "line_count": len(_lf_lines(content)), "byte_length": len(content)}
    result.update(_context(content, path, editor.stage, editor.git_stderr))
    result["instruction"] = (
        "No change was applied. The rejected diff is a proposal, not file contents. "
        "Rebuild the diff against this checked source snapshot; preserve exact whitespace and EOF markers. "
        "Use read_file if more source is needed. A corrected apply_diff still requires manual approval.")
    if tests_protected:
        result["instruction"] = "No change was applied. Tests are read-only; change permitted source files instead."
    # Context construction can take time. Never label a now-stale excerpt current.
    try:
        editor._check_current()
    except (ValueError, OSError, RuntimeError):
        return rejection_feedback(editor, path, source_changed=True)
    assert len(json.dumps(result, ensure_ascii=True).encode("utf-8")) <= MAX_RECOVERY_JSON_BYTES
    return result
