"""Allowlisted Respan logging with the bounded search-content exception in ADR 010."""

from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime, timezone
import os
import json
import re
from time import monotonic
from uuid import uuid4

import requests

from harness.diagnostics import redact_secrets
from harness.discovery import filtered_line, permitted_path
from harness.budget import MAX_COST_DIGITS


RESPAN_URL = "https://api.respan.ai/api/request-logs/bulk/"
TRACE_TIMEOUT = 5
MAX_SPANS = 500
MAX_SEARCH_TRACE_MATCHES = 5
MAX_SEARCH_TRACE_CHARS = 200
MAX_SEARCH_TRACE_BYTES = 2048
MAX_RUN_SEARCH_TRACE_BYTES = 8192


def _search_evidence(value, budget: int) -> dict | None:
    """Rebuild only permitted fields, with independent privacy and size checks."""
    if not isinstance(value, dict) or not isinstance(value.get("matches"), list):
        return None
    evidence = {"matches": [], "truncated": value.get("truncated") is True}
    skipped = value.get("skipped_files")
    if type(skipped) is int and 0 <= skipped <= 4096:
        evidence["skipped_files"] = skipped
    limit = min(budget, MAX_SEARCH_TRACE_BYTES)
    for match in value["matches"]:
        if not isinstance(match, dict):
            evidence["truncated"] = True
            continue
        path, number, text = match.get("path"), match.get("line_number"), match.get("text")
        if (not permitted_path(path) or type(number) is not int or not 1 <= number <= 256 * 1024
                or not isinstance(text, str)):
            evidence["truncated"] = True
            continue
        text = filtered_line(text)
        evidence["truncated"] |= len(text) > MAX_SEARCH_TRACE_CHARS
        evidence["matches"].append({"path": path, "line_number": number,
                                    "text": text[:MAX_SEARCH_TRACE_CHARS]})
        if (len(evidence["matches"]) > MAX_SEARCH_TRACE_MATCHES
                or len(json.dumps(evidence, ensure_ascii=True).encode("utf-8")) > limit):
            evidence["matches"].pop()
            evidence["truncated"] = True
            break
    return evidence if len(json.dumps(evidence).encode("utf-8")) <= limit else None


@dataclass(frozen=True)
class TraceExportResult:
    trace_id: str
    status: str
    code: str | None = None


def _redact(value):
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, dict):
        return {key: _redact(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def _label(value: str, fallback: str) -> str:
    # Names/IDs cannot become a back door for exporting code or free-form prose.
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./:-]{0,199}", value):
        return redact_secrets(value)
    return fallback


def _cost_metadata(event: dict) -> dict:
    """Project only exact numeric cost fields; never copy a raw event object."""
    result = {}
    for key in ("max_cost_usd", "reported_cost_usd", "accumulated_cost_usd", "overrun_usd"):
        value = event.get(key)
        if (type(value) is Decimal and value.is_finite() and value >= 0
                and len(value.as_tuple().digits) <= MAX_COST_DIGITS):
            result[key] = str(value)
        elif key in event and value is None:
            result[key] = None
    for key in ("cost_complete", "budget_overrun"):
        if type(event.get(key)) is bool:
            result[key] = event[key]
        elif key in event and event[key] is None:
            result[key] = None
    for key in ("cost_accounted_calls", "cost_attempts"):
        value = event.get(key)
        if type(value) is int and value >= 0:
            result[key] = value
    return result


class RunTrace:
    """Collect allowlisted lifecycle fields; never receive prompts or arguments.

    Model/tool spans are siblings under the run. model_span_id records causal
    linkage without claiming a tool ran inside an already-finished HTTP span.
    """

    def __init__(self, model: str, max_model_calls: int):
        self.trace_id = uuid4().hex
        self.model = _label(model, "unknown_model")
        self.limit = max_model_calls
        self.logs: list[dict] = []
        self._started: dict[str, float] = {}
        self._models: dict[int, str] = {}
        self._active_tools: dict[tuple[int, str], str] = {}
        self._overflow = False
        self._search_bytes = 0
        self.root_id = self._start("workflow", "icode.tools", None, {})

    def _start(self, kind: str, name: str, parent: str | None, metadata: dict) -> str:
        span_id = uuid4().hex
        if len(self.logs) >= MAX_SPANS:
            self._overflow = True
            return span_id
        now = datetime.now(timezone.utc).isoformat()
        row = {"unique_id": span_id, "span_unique_id": span_id,
               "trace_unique_id": self.trace_id, "span_name": name,
               "span_workflow_name": "icode.tools", "log_type": kind,
               "model": self.model, "start_time": now, "metadata": metadata}
        if parent is not None:
            row["span_parent_id"] = parent
        self.logs.append(row)
        self._started[span_id] = monotonic()
        return span_id

    def _end(self, span_id: str, outcome: str) -> dict | None:
        if outcome not in ("success", "cancelled", "error", "api_error", "protocol_error",
                           "model_finished", "call_limit", "budget_limit", "cost_unavailable",
                           "user_interrupted", "test_baseline_error", "test_integrity_error"):
            outcome = "error"
        row = next((item for item in self.logs if item["span_unique_id"] == span_id), None)
        if row is not None:
            row["timestamp"] = datetime.now(timezone.utc).isoformat()
            row["latency"] = max(0.0, monotonic() - self._started[span_id])
            row["metadata"]["outcome"] = outcome
            row["status_code"] = 500 if outcome in ("api_error", "protocol_error", "error", "test_baseline_error", "test_integrity_error") else 200
        return row

    def record(self, event: dict) -> None:
        """Ignore unknown fields instead of copying event/request dictionaries."""
        kind = event["event"]
        round_number = event["round"]
        if kind == "verification":
            value = event.get("verification_status")
            if value in ("passed", "failed", "unverified"):
                self.logs[0]["metadata"]["verification_status"] = value
        elif kind == "budget":
            self.logs[0]["metadata"].update(_cost_metadata(event))
        elif kind == "model_start":
            self._models[round_number] = self._start(
                "chat", "openrouter.chat", self.root_id, {"round": round_number})
        elif kind == "model_end":
            span_id = self._models[round_number]
            if not event["attempted"]:
                self.logs[:] = [row for row in self.logs if row["span_unique_id"] != span_id]
                self._started.pop(span_id, None)
                return
            for previous in self.logs:
                if (previous["span_name"] in ("search_text", "search_semantic")
                        and previous["metadata"]["round"] < round_number
                        and ((previous["span_name"] == "search_text" and "search_result" in previous["metadata"])
                             or previous["span_name"] == "search_semantic")):
                    previous["metadata"]["feedback_in_model_request"] = True
            row = self._end(span_id, event["outcome"])
            if row is not None:
                row["metadata"].update(_cost_metadata(event))
                for key in ("prompt_tokens", "completion_tokens"):
                    value = event.get(key)
                    if type(value) is int and value >= 0:
                        row[key] = value
        elif kind == "tool_start":
            name = event["tool"] if event["tool"] in (
                "read_file", "apply_diff", "run_tests", "list_files", "read_lines", "search_text", "search_semantic", "create_file") else "unknown_tool"
            call_id = _label(event["tool_call_id"], "omitted_id")
            self._active_tools[(round_number, event["tool_call_id"])] = self._start(
                "tool", name, self.root_id, {"round": round_number,
                    "model_span_id": self._models[round_number], "tool_call_id": call_id})
        elif kind == "test_start":
            span_id = self._active_tools[(round_number, event["tool_call_id"])]
            row = next((item for item in self.logs if item["span_unique_id"] == span_id), None)
            if (row is not None and row["span_name"] in ("apply_diff", "create_file")
                    and event.get("test_trigger") == "after_" + row["span_name"]):
                row["metadata"].update(test_trigger=event["test_trigger"], test_status="unverified")
        elif kind == "tool_end":
            row = self._end(self._active_tools[(round_number, event["tool_call_id"])], event["outcome"])
            if row is not None and row["span_name"] == "search_semantic":
                # Only primitive counts and controlled codes; never copy matches.
                raw = event.get("semantic_search")
                metadata = {}
                if isinstance(raw, dict):
                    for key, limit in (("result_count", 3), ("skipped_files", 4096), ("skipped_blocks", 2 * 1024 * 1024)):
                        value = raw.get(key)
                        if type(value) is int and 0 <= value <= limit:
                            metadata[key] = value
                    if type(raw.get("truncated")) is bool:
                        metadata["truncated"] = raw["truncated"]
                    if isinstance(raw.get("code"), str) and raw["code"] in {
                        "index_empty", "invalid_arguments", "query_too_long", "model_unavailable",
                        "model_mismatch", "cache_unavailable", "unsafe_cache", "index_limit",
                        "embedding_failed", "text_too_long", "semantic_failed", "tests_changed",
                    }:
                        metadata["code"] = raw["code"]
                row["metadata"]["semantic_search"] = metadata
                row["metadata"]["feedback_in_model_request"] = False
            if row is not None and row["span_name"] == "search_text" and event["outcome"] == "success":
                evidence = _search_evidence(event.get("search_result"),
                                            MAX_RUN_SEARCH_TRACE_BYTES - self._search_bytes)
                if evidence is not None:
                    self._search_bytes += len(json.dumps(evidence, ensure_ascii=True).encode("utf-8"))
                    row["metadata"]["search_result"] = evidence
                    row["metadata"]["feedback_in_model_request"] = False
                else:
                    row["metadata"]["search_result_omitted"] = True
            if row is not None and row["span_name"] in ("run_tests", "apply_diff", "create_file"):
                if event.get("test_trigger") in ("explicit", "after_apply_diff", "after_create_file"):
                    row["metadata"]["test_trigger"] = event["test_trigger"]
                if event.get("test_status") in ("passed", "failed", "unverified"):
                    row["metadata"]["test_status"] = event["test_status"]
                counts = event.get("test_counts", {})
                if isinstance(counts, dict):
                    for key in ("passed", "failed", "error", "skipped", "expected_failure", "unexpected_success"):
                        value = counts.get(key)
                        if type(value) is int and value >= 0:
                            row["metadata"]["tests_" + key] = value
                value = event.get("test_exit_code")
                if type(value) is int and 0 <= value <= 255:
                    row["metadata"]["test_exit_code"] = value

    def finish(self, *, stop_reason: str, model_calls: int, recording_failed: bool = False) -> TraceExportResult:
        """Export once; an export failure never changes model/tool behavior."""
        # An interrupt can leave one operation open; close its timing explicitly.
        for row in self.logs:
            if row["span_unique_id"] != self.root_id and "timestamp" not in row:
                self._end(row["span_unique_id"], "user_interrupted")
        root = self._end(self.root_id, stop_reason)
        root["metadata"].update(max_model_calls=self.limit, model_calls=model_calls)
        if recording_failed:
            return TraceExportResult(self.trace_id, "error", "recording_error")
        if self._overflow:
            return TraceExportResult(self.trace_id, "error", "too_many_spans")
        key = os.getenv("RESPAN_API_KEY")
        if not key:
            return TraceExportResult(self.trace_id, "disabled", "missing_key")
        try:
            response = requests.post(RESPAN_URL, json={"logs": _redact(self.logs)},
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                                     timeout=TRACE_TIMEOUT, allow_redirects=False)
            if not 200 <= response.status_code < 300:
                return TraceExportResult(self.trace_id, "error", "http_error")
            data = response.json()
            if not isinstance(data, dict):
                return TraceExportResult(self.trace_id, "error", "invalid_response")
            success, errors, details = data.get("success_count"), data.get("error_count"), data.get("errors")
            if (type(success) is not int or type(errors) is not int or success < 0 or errors < 0
                    or success + errors != len(self.logs) or not isinstance(details, list)
                    or len(details) != errors):
                return TraceExportResult(self.trace_id, "error", "invalid_response")
            if errors:
                return TraceExportResult(self.trace_id, "error", "partial_failure")
            return TraceExportResult(self.trace_id, "accepted")
        except requests.Timeout:
            return TraceExportResult(self.trace_id, "error", "timeout")
        except ValueError:
            # requests.JSONDecodeError is both ValueError and RequestException.
            return TraceExportResult(self.trace_id, "error", "invalid_response")
        except requests.RequestException:
            return TraceExportResult(self.trace_id, "error", "network_error")
