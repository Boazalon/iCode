"""Bounded orchestration with content-free lifecycle reporting."""

from dataclasses import dataclass, field
from collections.abc import Callable
import json

import requests

from harness.llm_client import (
    ModelMetrics, OpenRouterAPIError, OpenRouterProtocolError, ask_model_with_tools,
)
from harness.tools import TOOL_DEFINITIONS, WorkspaceTools
from harness.diff_instructions import unified_diff_instructions
from harness.workspace import Workspace
from harness.tracing import RunTrace, TraceExportResult


SYSTEM_PROMPT = (
    "You are a Python coding assistant working in a user-selected demo workspace. "
    "Use read_file to read an existing relative Python path before proposing edits. "
    "Every patch requires "
    "user approval. After an applied patch, read again before another edit. "
    "Use tool results to guide your next action; do not claim a failed or cancelled "
    "patch was applied. You cannot run tests; an edit does not verify behavior.\n\n"
    + unified_diff_instructions("path", tools=True)
)


@dataclass
class ToolLoopResult:
    max_model_calls: int
    model_calls: int
    stop_reason: str
    patch_applied: bool
    patch_cancelled: bool
    # Contains source/arguments in memory for the next turn, never a safe log.
    messages: list[dict] = field(repr=False)
    tracing: TraceExportResult | None = None


def _reject_constant(value: str):
    raise ValueError("Non-standard JSON constant")


def _execute_call(call: dict, tools: WorkspaceTools) -> dict:
    function = call["function"]
    name = function["name"]
    if name not in ("read_file", "apply_diff"):
        return {"status": "error", "code": "unknown_tool",
                "message": "Only read_file and apply_diff are supported."}
    try:
        arguments = json.loads(function["arguments"], parse_constant=_reject_constant)
    except (ValueError, TypeError, RecursionError):
        return {"status": "error", "code": "invalid_arguments",
                "message": "Tool arguments must be valid JSON."}
    # WorkspaceTools validates the exact fields/types; the model cannot supply
    # a workspace root or approval callback. Only this allowlisted dispatch runs.
    return tools.execute(name, arguments)


def run_tool_loop(
    model: str, request: str, workspace: Workspace, *, max_model_calls: int = 5,
    on_tool_event: Callable[[dict], None] | None = None,
    trace: RunTrace | None = None,
) -> ToolLoopResult:
    """Run one request, returning history and outcomes without printing a summary.

    Count actual HTTP attempts via client metrics, including failed attempts.
    Preflight failures count zero. The observer receives tool names/status/error
    codes and sanitized patch failure stage/reason, never raw diagnostics,
    arguments, source or conversation messages. Trace events remain metadata-only.
    Approved changes are retained if a later request fails or hits the limit.
    """
    if type(max_model_calls) is not int or max_model_calls < 1:
        raise ValueError("max_model_calls must be a positive integer")
    if not isinstance(request, str) or not request.strip():
        raise ValueError("request must be a non-empty string")
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": request}]
    tools = WorkspaceTools(workspace)
    metrics = ModelMetrics()
    patch_applied = patch_cancelled = False
    trace = trace if trace is not None else RunTrace(model, max_model_calls)
    recording_failed = False

    def trace_event(event: dict) -> None:
        nonlocal recording_failed
        try:
            trace.record(event)
        except Exception:
            # Telemetry cannot prevent a tool action or cause it to be repeated.
            recording_failed = True

    def finish(reason: str) -> ToolLoopResult:
        try:
            exported = trace.finish(stop_reason=reason, model_calls=metrics.calls,
                                    recording_failed=recording_failed)
        except Exception:
            exported = TraceExportResult(trace.trace_id, "error", "recording_error")
        return ToolLoopResult(max_model_calls, metrics.calls, reason,
                              patch_applied, patch_cancelled, messages, exported)

    try:
        while metrics.calls < max_model_calls:
            before_calls = metrics.calls
            round_number = before_calls + 1
            trace_event({"event": "model_start", "round": round_number})
            outcome = "success"
            try:
                assistant = ask_model_with_tools(model, messages, TOOL_DEFINITIONS, metrics=metrics)
            except OpenRouterProtocolError:
                outcome = "protocol_error"
            except (OpenRouterAPIError, requests.RequestException, ValueError):
                outcome = "api_error"
            except KeyboardInterrupt:
                outcome = "user_interrupted"
            finally:
                trace_event({"event": "model_end", "round": round_number,
                             "attempted": metrics.calls > before_calls, "outcome": outcome,
                             "prompt_tokens": metrics.prompt_tokens, "completion_tokens": metrics.output_tokens})
            if outcome != "success":
                return finish(outcome)

            calls = assistant.get("tool_calls") or []
            # Validate the whole batch before any tool side effect. The client
            # also checks these envelope fields; orchestration owns dispatch.
            ids = [call.get("id") for call in calls]
            if (any(not isinstance(call_id, str) or not call_id.strip() for call_id in ids)
                    or len(ids) != len(set(ids))):
                return finish("protocol_error")
            messages.append(assistant)
            if not calls:
                return finish("model_finished")
            for call in calls:
                name = call["function"]["name"]
                safe_name = name if name in ("read_file", "apply_diff") else "unknown_tool"
                trace_event({"event": "tool_start", "round": round_number,
                             "tool": safe_name, "tool_call_id": call["id"]})
                if on_tool_event is not None:
                    on_tool_event({"event": "requested", "tool": safe_name})
                result = _execute_call(call, tools)
                trace_event({"event": "tool_end", "round": round_number,
                             "tool_call_id": call["id"], "outcome": result["status"]})
                if call["function"]["name"] == "apply_diff":
                    patch_applied |= result["status"] == "success"
                    patch_cancelled |= result["status"] == "cancelled"
                messages.append({"role": "tool", "tool_call_id": call["id"],
                                 "content": json.dumps(result, ensure_ascii=True, allow_nan=False)})
                if on_tool_event is not None:
                    event = {"event": "result", "tool": safe_name, "status": result["status"]}
                    if "code" in result:
                        event["code"] = result["code"]
                    if result.get("code") in ("patch_failed", "source_changed"):
                        event["stage"] = result["stage"]
                        event["message"] = result["message"]
                    on_tool_event(event)
        return finish("call_limit")
    except KeyboardInterrupt:
        return finish("user_interrupted")
