"""Bounded orchestration with filtered search evidence and lifecycle reporting."""

from dataclasses import dataclass, field
from collections.abc import Callable
import json
from decimal import Decimal

import requests

from harness.llm_client import (
    ModelMetrics, OpenRouterAPIError, OpenRouterProtocolError, ask_model_with_tools,
)
from harness.tools import TOOL_DEFINITIONS, TOOL_NAMES, WorkspaceTools
from harness.diff_instructions import unified_diff_instructions
from harness.workspace import Workspace
from harness.tracing import RunTrace, TraceExportResult
from harness.test_integrity import TestBaseline, TestIntegrityError
from harness.docker_test_runner import TEST_COMMAND, DEFAULT_TIMEOUT, workspace_matches
from harness.budget import BudgetGuard


SYSTEM_PROMPT = (
    "You are a Python coding assistant working in a user-selected demo workspace. "
    "Discover paths using list_files with an empty argument object and search_text "
    "with a case-sensitive literal query. Use read_lines with path, start_line and "
    "end_line for a one-based inclusive range. Use search_semantic with a natural-language "
    "query to find code by meaning. It refreshes a local index and returns up to three "
    "distinct blocks with path, name, inclusive start_line/end_line and similarity score. "
    "Read a returned range using read_lines before deciding what to inspect further. "
    "Check semantic refresh.truncated, skipped_files and skipped_blocks for incomplete "
    "coverage. index_empty means no blocks were indexed; model/cache/search errors "
    "are local failures, not proof that code is absent. Use list_files/search_text "
    "when semantic search is unavailable. Discovery excludes sensitive/generated "
    "files, filters sensitive content and bounds results; check truncated and "
    "skipped_files before assuming a search was exhaustive. Discovery does not "
    "capture a version for editing. "
    "Use read_file to read an existing relative Python path before proposing edits. "
    "Use create_file with path and complete content only for a new .py file in an "
    "existing directory; it requires manual approval and never overwrites a file. "
    "Do not use apply_diff to create files. After creating a file, read_file is "
    "still required before editing it. "
    "Every patch requires "
    "user approval. After an applied patch, read again before another edit. "
    "Use tool results to guide your next action; do not claim a failed or cancelled "
    "patch was applied. After a rejected apply_diff, use its recovery source state, "
    "version, EOF facts and exact source_context when present; rejected proposals are "
    "not current file contents. If recovery requires_read_file is true, call read_file "
    "again before editing. Rebuild context from actual source, preserving whitespace "
    "and EOF; do not invent a source version from a failed patch. "
    "Use run_tests with an empty argument object to run the full "
    "demo suite. It returns passed, failed or unverified, test details, stdout, stderr "
    "and exit status. Tests are read-only. A failed test may guide a source-code "
    "repair; infrastructure failures are not proof of a source defect. "
    "After every applied diff or successful file creation the harness automatically runs the full suite and "
    "includes its result in that tool result; do not repeat run_tests merely "
    "to obtain the same immediate feedback. If tests fail, read the updated source, "
    "propose a source repair and use the next automatic result. Approved edits remain "
    "on disk after failures. A final reply or an applied edit alone is not verification.\n\n"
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
    test_baseline_error: str | None = None
    verification_status: str = "unverified"
    verification_reason: str | None = "not_run"
    file_created: bool = False
    creation_cancelled: bool = False
    max_cost_usd: Decimal | None = None
    accumulated_cost_usd: Decimal | None = None
    cost_complete: bool | None = None
    cost_accounted_calls: int | None = None
    budget_overrun: bool | None = None
    overrun_usd: Decimal | None = None
    api_error_reason: str | None = None


def _reject_constant(value: str):
    raise ValueError("Non-standard JSON constant")


def _execute_call(call: dict, tools: WorkspaceTools) -> dict:
    function = call["function"]
    name = function["name"]
    if name not in TOOL_NAMES:
        return {"status": "error", "code": "unknown_tool",
                "message": "Only the advertised workspace tools are supported."}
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
    max_cost_usd: Decimal | None = None,
) -> ToolLoopResult:
    """Run one request, returning history and outcomes without printing a summary.

    Count actual HTTP attempts via client metrics, including failed attempts.
    Preflight failures count zero. The observer receives tool names/status/error
    codes, sanitized patch failure reasons and redacted test feedback, never
    arguments, source reads or conversation messages. Only search tracing receives
    a filtered result projection; other trace events remain metadata-only.
    Approved changes are retained if a later request fails or hits the limit.
    """
    if type(max_model_calls) is not int or max_model_calls < 1:
        raise ValueError("max_model_calls must be a positive integer")
    if not isinstance(request, str) or not request.strip():
        raise ValueError("request must be a non-empty string")
    budget = BudgetGuard(max_cost_usd) if max_cost_usd is not None else None
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": request}]
    baseline = None
    baseline_error = None
    verification_status = "unverified"
    verification_reason = "not_run"
    tested_source_hash = None
    metrics = ModelMetrics()
    if budget is not None:
        metrics.capture_exact_cost = True
    patch_applied = patch_cancelled = False
    file_created = creation_cancelled = False
    trace = trace if trace is not None else RunTrace(model, max_model_calls)
    recording_failed = False
    api_error_reason = None

    def trace_event(event: dict) -> None:
        nonlocal recording_failed
        try:
            trace.record(event)
        except Exception:
            # Telemetry cannot prevent a tool action or cause it to be repeated.
            recording_failed = True

    def finish(reason: str) -> ToolLoopResult:
        nonlocal baseline_error, verification_status, verification_reason
        if baseline is not None:
            try:
                baseline.verify(workspace.root)
            except TestIntegrityError:
                baseline_error = "tests_changed"
            if baseline_error is not None:
                reason = "test_integrity_error"
        if baseline_error is not None:
            verification_status, verification_reason = "unverified", baseline_error
        elif verification_status in ("passed", "failed") and not workspace_matches(workspace, tested_source_hash):
            verification_status, verification_reason = "unverified", "workspace_changed_since_tests"
        trace_event({"event": "verification", "round": metrics.calls,
                     "verification_status": verification_status})
        cost = budget.snapshot() if budget is not None else {}
        if budget is not None:
            trace_event({"event": "budget", "round": metrics.calls, **cost})
        try:
            exported = trace.finish(stop_reason=reason, model_calls=metrics.calls,
                                    recording_failed=recording_failed)
        except Exception:
            exported = TraceExportResult(trace.trace_id, "error", "recording_error")
        return ToolLoopResult(max_model_calls, metrics.calls, reason,
                              patch_applied, patch_cancelled, messages, exported, baseline_error,
                              verification_status, verification_reason,
                              file_created=file_created, creation_cancelled=creation_cancelled,
                              api_error_reason=api_error_reason if reason == "api_error" else None,
                              **{key: value for key, value in cost.items() if key != "cost_attempts"})

    try:
        try:
            baseline = TestBaseline.capture(workspace)
        except TestIntegrityError as error:
            baseline_error = str(error)
            return finish("test_baseline_error")
        tools = WorkspaceTools(workspace, test_baseline=baseline)
        while metrics.calls < max_model_calls:
            if baseline_error is not None:
                return finish("test_integrity_error")
            try:
                baseline.verify(workspace.root)
            except TestIntegrityError:
                return finish("test_integrity_error")
            if budget is not None and budget.stop_reason is not None:
                return finish(budget.stop_reason)
            before_calls = metrics.calls
            round_number = before_calls + 1
            trace_event({"event": "model_start", "round": round_number})
            outcome = "success"
            try:
                assistant = ask_model_with_tools(model, messages, TOOL_DEFINITIONS, metrics=metrics)
            except OpenRouterProtocolError:
                outcome = "protocol_error"
            except OpenRouterAPIError as error:
                outcome = "api_error"
                api_error_reason = error.reason
            except (requests.RequestException, ValueError):
                outcome = "api_error"
                api_error_reason = "unknown"
            except KeyboardInterrupt:
                outcome = "user_interrupted"
            finally:
                attempted = metrics.calls > before_calls
                if budget is not None and attempted:
                    budget.record(metrics.calls, metrics.exact_cost_usd)
                cost = {"reported_cost_usd": metrics.exact_cost_usd, **budget.snapshot()} if budget is not None else {}
                trace_event({"event": "model_end", "round": round_number,
                             "attempted": attempted, "outcome": outcome,
                             "prompt_tokens": metrics.prompt_tokens, "completion_tokens": metrics.output_tokens,
                             **cost})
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
                safe_name = name if name in TOOL_NAMES else "unknown_tool"
                trace_event({"event": "tool_start", "round": round_number,
                             "tool": safe_name, "tool_call_id": call["id"]})
                if on_tool_event is not None:
                    requested = {"event": "requested", "tool": safe_name}
                    if name == "run_tests":
                        requested.update(test_command=TEST_COMMAND, test_timeout_seconds=DEFAULT_TIMEOUT)
                    on_tool_event(requested)
                try:
                    if baseline_error is not None:
                        raise TestIntegrityError("tests_changed")
                    baseline.verify(workspace.root)
                    result = _execute_call(call, tools)
                except TestIntegrityError:
                    baseline_error = "tests_changed"
                    result = {"status": "error", "code": "tests_changed",
                              "message": "Demo tests changed; this action was not executed."}
                if name in ("apply_diff", "create_file") and result["status"] == "success":
                    # Publication already happened. Record it before tests can fail
                    # or be interrupted; never roll back an approved edit.
                    if name == "apply_diff":
                        patch_applied = True
                    else:
                        file_created = True
                    verification_status, verification_reason = "unverified", "tests_not_completed"
                    tested_source_hash = None
                    trace_event({"event": "test_start", "round": round_number,
                                 "tool_call_id": call["id"], "test_trigger": "after_" + name})
                    if on_tool_event is not None:
                        on_tool_event({"event": "tests_requested", "tool": name,
                                       "test_command": TEST_COMMAND, "test_timeout_seconds": DEFAULT_TIMEOUT})
                    result["tests"] = tools.run_tests()["tests"]
                if "tests" in result:
                    tests = result["tests"]
                    verification_status, verification_reason = tests["status"], tests["reason"]
                    tested_source_hash = tests["source_hash"]
                    if verification_status in ("passed", "failed") and not tested_source_hash:
                        verification_status, verification_reason = "unverified", "missing_source_identity"
                if result.get("code") == "tests_changed" or result.get("tests", {}).get("reason") == "tests_changed":
                    baseline_error = "tests_changed"
                ended = {"event": "tool_end", "round": round_number,
                         "tool_call_id": call["id"], "outcome": result["status"]}
                if name == "search_text" and result["status"] == "success":
                    # Explicit projection, never the query or raw result object.
                    ended["search_result"] = {key: result[key] for key in
                                              ("matches", "truncated", "skipped_files")}
                if name == "search_semantic":
                    coverage = result.get("refresh", {})
                    ended["semantic_search"] = {
                        "result_count": len(result.get("matches", [])),
                        "code": result.get("code"),
                    }
                    for key in ("truncated", "skipped_files", "skipped_blocks"):
                        if key in coverage:
                            ended["semantic_search"][key] = coverage[key]
                if "tests" in result:
                    tests = result["tests"]
                    ended.update(test_status=tests["status"], test_counts=tests["counts"],
                                 test_exit_code=tests["exit_code"],
                                 test_trigger="after_" + name if name in ("apply_diff", "create_file") else "explicit")
                trace_event(ended)
                if call["function"]["name"] == "apply_diff":
                    patch_applied |= result["status"] == "success"
                    patch_cancelled |= result["status"] == "cancelled"
                elif name == "create_file":
                    creation_cancelled |= result["status"] == "cancelled"
                messages.append({"role": "tool", "tool_call_id": call["id"],
                                 "content": json.dumps(result, ensure_ascii=True, allow_nan=False)})
                if on_tool_event is not None:
                    event = {"event": "result", "tool": safe_name, "status": result["status"]}
                    if "code" in result:
                        event["code"] = result["code"]
                    if result.get("code") in ("patch_failed", "source_changed"):
                        event["stage"] = result["stage"]
                        event["message"] = result["message"]
                    if "tests" in result:
                        event["tests"] = result["tests"]
                    on_tool_event(event)
        if budget is not None and budget.stop_reason is not None:
            return finish(budget.stop_reason)
        return finish("call_limit")
    except KeyboardInterrupt:
        return finish("user_interrupted")
