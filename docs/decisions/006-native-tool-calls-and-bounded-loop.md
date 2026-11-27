# 006: Add native OpenRouter tool calls with a bounded tool loop

## Date
2026-11-22

## Status
Accepted by the student. The initial checkpoint authorized documentation only.
The student subsequently authorized tasks 2–6: the dedicated native-tool client,
shared HTTP code, local tools, bounded conversation loop, CLI tools mode and
offline tests, followed by the separate Respan exporter in ADR 007. Those layers
are implemented and verified offline. As of 2026-11-27, the student completed
a successful native-tools edit, explicit approval, isolated behavior verification
and a one-call-limit demonstration. The verified route-count demo was promoted
on explicit instruction; Respan dashboard verification is recorded in ADR 007.
Milestone 3 functionality is ready for closure; commit/push await separate approval.
Implementation commit reference: none.

## Context
Exercise 1, Milestone 3 in `../assignment/Assignment _2.pdf` (page 3) requires
two native tools, matching tool-call results, workspace confinement and an
enforced model-call limit. The same factorial demo must continue to be used.

The current client returns text and rejects tool-call responses. The CLI reads
`factorial.py` before requesting a whole file or diff. `Workspace` already checks
resolved-path confinement, and `FilePatch` captures source bytes, validates a
single-file diff on a temporary copy, previews it and requires approval.
ADRs 001–005 describe behavior that must remain compatible.

## Considered Options
| Option | Advantages | Disadvantages and suitability |
| --- | --- | --- |
| Change `ask_model` to return either text or a structured tool response | One public entry point | Changes the existing contract and complicates callers and regression testing; more suitable for a deliberately redesigned client API. |
| Add a dedicated native-tool interface with shared HTTP code | Preserves existing interfaces and text validation; small, explicit separation | Two public entry points must be maintained; shared transport changes still need regression tests. Selected. |

For execution, reuse `FilePatch` rather than build a second patch engine.
A separate engine could support different edit formats but would duplicate
security checks, source-version protection and approval handling without a
Milestone 3 requirement. No agent framework or schema dependency is needed for
the small, explicitly validated protocol.

## Decision
### Client and CLI compatibility
Add a dedicated structured-response interface in `harness/llm_client.py` for
native tools and conversation messages. Share HTTP transport and common response
checks without changing the signatures, return values, payload behavior or
text-only validation of the existing generation interfaces.

Retain direct OpenRouter requests, request timeouts and bounded output tokens.
The tools path accepts valid tool-call responses, including null text content;
it rejects truncation and malformed response envelopes before executing tools.
Preserve assistant message fields needed for subsequent provider requests.

Add a separate `--mode tools` CLI branch. Preserve the default `whole-file`
mode, existing `diff` behavior, diagnostics and comparison experiment behavior.
The dedicated loop belongs in `harness/tool_loop.py`; tool definitions and
validated dispatch belong in `harness/tools.py`. These are planned components,
not files implemented by this decision record.

### Tool protocol and workspace
Expose exactly two native function tools:
- `read_file(path)` returns file content or a defined error.
- `apply_diff(path, diff)` returns an applied, cancelled or error result.

Use explicit argument checks: a JSON object, required string fields and no
unexpected fields. Dispatch only these two known names. The harness, not the
model, chooses the workspace root. Reuse existing workspace and patch path
validation; reject traversal outside the root, absolute tool paths, symlinks and
unsafe patch targets. Retain the existing regular Python-file edit scope and
single-file diff restrictions; do not introduce broader editing behavior.

When reading an editable file, construct and retain its `FilePatch` instance.
Return UTF-8 text decoded from that instance's captured `original_content`, not
from a second filesystem read. Apply a later diff through that same instance;
require a prior successful read of the same target. Invalidate the snapshot
after successful publication and require another read before another patch.

Keep existing header checks, source-byte comparisons, Git recount/check/apply
on a temporary copy, syntax validation, redacted Preview, explicit user approval,
permission preservation and atomic replacement. Do not automatically approve,
rewrite a diff or fall back to whole-file replacement.

### Conversation loop and stopping
Start with the user's request and tool definitions, without automatically
reading the demo into the prompt. Only a native model request activates a tool.
Append the assistant message containing its tool calls, then one `role=tool`
result for each call using its original `tool_call_id`. Include definitions and
the accumulated conversation in each subsequent model request.

Handle multiple calls in a response sequentially, preserving one result per ID.
Return recoverable argument, unknown-tool, patch and cancellation outcomes to
the model. Reject missing or duplicate call IDs as protocol errors before
dispatching that response. Stop on a final response without tool calls, a fatal
API/protocol error, user interruption or the model-call limit.

Enforce `--max-model-calls` in harness code, with the planned default of 5.
Validate a positive integer, check the budget before each request and increment
the run counter immediately before each HTTP attempt. Failed attempts count;
preflight failures before an HTTP attempt do not. Do not add automatic retries.
Tool invocations do not increment the model-call counter.

Process tool requests from the last permitted model response normally, including
patch approval, but do not make another model request. Their results remain in
local conversation history; the summary must state that the call limit prevented
the next model request. Do not claim the model received results that were never
sent. Multiple tool actions or repeated errors cannot bypass the request gate.

Always print the configured limit, attempted call count and stop reason for a
tools-mode run, including failure and interruption paths. Report patch outcomes
separately: model completion is not proof of an applied or behaviorally correct
edit. Preserve any already approved edits when a later call fails or hits the
limit; do not imply run-wide rollback.

## Rationale
This implements the native protocol directly while retaining the student's
existing patch mechanism and earlier milestones. Capturing once at read time
ensures the model and patch validator use the same source version. Local
validation, approval and call accounting keep authority in the harness rather
than relying on model instructions.

## Consequences
- Conversation history and captured source versions introduce per-run state.
  Repeated reads/results increase input size, so keep the demo and budget small.
- Tool schemas guide the model but do not replace local argument validation.
- Existing optimistic source checks are not a filesystem lock; the documented
  final check/replace race remains. Syntax and approval do not establish behavior.
- No generated code is executed here. Unit-test execution belongs to Milestone 4;
  search, indexing and multi-file editing remain outside this implementation.
- No new dependency is planned. Shared HTTP changes require regression coverage.
- Tracing is specified separately in [ADR 007](007-minimal-respan-tracing.md).

## Required Verification
The original verification checklist below is fulfilled by the tests and live
evidence recorded later in this ADR and in the experiment closure:
- Mock HTTP and disable dotenv loading; use fake credentials. Check both tool
  definitions, structured replies with null content, bounds, HTTP/JSON failures,
  malformed envelopes and truncation without tool execution.
- Verify assistant/tool history, original IDs, multiple calls, unknown names,
  invalid JSON, missing/wrong/extra arguments and error-driven continuation.
  Missing/duplicate IDs must prevent dispatch of the response.
- Verify text without native tool calls causes no file operation.
- Use temporary workspaces and real local Git to cover read -> diff -> explicit
  approval -> final response, without executing generated Python.
- Test traversal, absolute paths, symlinks, missing/unsafe targets, mismatched
  diff headers, invalid Python, no prior read, stale snapshots and external edits
  both after reading and during approval. Failures/cancellation preserve bytes.
- Test limits of 1 and N, repeated tool requests/errors, multiple tools per
  response, failed HTTP attempts, final-call tool processing, invalid limits and
  summary output on every exit path. Assert exactly N or fewer HTTP attempts.
- Run all existing regression tests, including legacy payloads, generation
  return types, diagnostics and edit-comparison behavior.
- Later, under separate live-call authorization, demonstrate the existing
  factorial demo using model-selected tools and a low-limit stop. Save actual
  outcomes without treating model completion as a functional test result.

## References
- Official assignment: `../assignment/Assignment _2.pdf`, pages 1–4.
- https://openrouter.ai/docs/guides/features/tool-calling
- ADRs 001–005, especially source-version handling in ADR 004.

## Task 2 Implementation and Verification (2026-11-22)
Added `ask_model_with_tools(model, messages, tools, *, metrics=None)` in
`harness/llm_client.py`, returning the complete validated assistant message as a
dictionary. It preserves raw argument strings, IDs, ordering and provider-specific
fields without decoding arguments, executing tools or appending to history.
Caller-supplied tool-result messages pass through unchanged. Response validation
checks function-call structure, unique non-empty IDs, string names/arguments,
content type and consistency with `finish_reason`. A null content is valid with
tool calls; a final reply requires non-empty text. Invalid argument JSON remains
raw for the future dispatcher to handle.

Extracted `_request_completion` for shared authentication, bounded HTTP requests,
metrics and envelope/truncation checks. Existing text interfaces and generation
prompts remain unchanged. No dependency, retry or new CLI behavior was added.

Executed `.venv/bin/python -B -m unittest discover -s tests`: all 127 tests passed
(109 existing and 18 new). New tests cover request payloads, ordinary and native
replies, exact field preservation, follow-up messages, malformed responses and
IDs, truncation, API/JSON errors, timeout accounting and optional metrics.
Subtests cover additional malformed values. HTTP was mocked and dotenv loading
was disabled in test imports; no live API calls or generated-code execution were
performed. Reviewed the code diff and ran `git diff --check` successfully.
No commit or push was performed; implementation commit reference remains none.

## Task 3 Implementation and Verification (2026-11-22)
Added `harness/tools.py` with exactly two native function definitions and a
per-run `WorkspaceTools` instance. `execute` accepts only the known names and
exact required string fields; it takes decoded argument objects, not JSON text.
It does not contact the model, manage history or correlate tool-call IDs.

`read_file` returns UTF-8 text decoded directly from a retained `FilePatch`
snapshot. A failed re-read discards that target's previous snapshot. `apply_diff`
requires a successful read of the same canonical relative path and passes the
unchanged diff to that instance's `apply`, without supplying an approval callback.
Successful publication consumes the snapshot. Cancellation retains it, but each
subsequent application still requires a new explicit user approval. No tool
argument can enable automatic approval.

Results use `status=success|cancelled|error`; read success includes `content` and
successful/cancelled results include `path`. Defined error codes are
`unknown_tool`, `invalid_arguments`, `invalid_path`, `read_failed`, `read_required`,
`source_changed` and `patch_failed`. Patch errors include the existing FilePatch
stage. Fixed messages avoid forwarding arbitrary filesystem/Git exception text.
The source-change code recognizes FilePatch's existing fixed error message;
changing that message later requires updating the adapter and its tests.

Canonical relative paths are checked before lookup; FilePatch remains the full
file/hidden-path/symlink/confinement validator at capture and publication. An
unsafe target without a successful snapshot cannot be edited and returns
`read_required` unless its path syntax was already rejected. Only existing
regular Python files are supported. FilePatch, Workspace and legacy code were
not modified. Existing optimistic filesystem race limitations remain unchanged.

Executed `.venv/bin/python -B -m unittest discover -s tests`: all 150 tests passed
(127 previous and 23 new tests in `tests/test_tools.py`, with additional subtests).
Tests cover exact snapshot bytes, dispatch, strict arguments, attempts to override
approval, approval/cancellation, repeated edits, stale sources before and during
approval, paths/traversal, forbidden files, file and parent symlinks, changed
targets, UTF-8/read failures, invalid/multi-file patches, invalid Python, Git
failure/timeout, replacement failure and unavailable input. Integration tests
use real FilePatch and Git on temporary fixtures, with mocked user interaction;
unit tests also substitute FilePatch to verify unchanged diff delegation.
No generated Python was executed, and no API call, demo modification, commit or
push was performed. Reviewed the new source/tests and checked whitespace.

## Task 4 Implementation and Verification (2026-11-23)
Added `harness/tool_loop.py` with
`run_tool_loop(model, request, workspace, *, max_model_calls=5)`. It owns a fresh
conversation and WorkspaceTools instance for each run, sends the two tool
definitions on every request, preserves original assistant messages including
provider fields, and appends one JSON-encoded tool result per original call ID.
It handles multiple tool calls in response order. Both client and orchestration
check IDs for the entire response before dispatch. Unknown tools and invalid
JSON arguments receive controlled error results; schema and workspace validation
remain delegated to WorkspaceTools. Non-standard JSON constants are rejected.
No source file is read automatically into the initial prompt.

The loop gates each request using cumulative `ModelMetrics.calls`, which the
client increments just before each HTTP attempt. Failed attempts count; missing
credentials before HTTP count zero. Invalid limits (including booleans) raise
ValueError before any request. There are no retries. Tools returned by the last
permitted call are processed, but their results are retained locally rather than
sent in an extra model request. A final answer on the last call is
`model_finished`, not `call_limit`.

`ToolLoopResult` returns the limit, attempted call count, stop reason, independent
`patch_applied`/`patch_cancelled` booleans and in-memory messages. The booleans
record whether any patch had each outcome, so both can be true. Stop reasons are
`model_finished`, `call_limit`, `api_error`, `protocol_error` and
`user_interrupted`. Already approved edits are retained on later failure.
Interrupted runs can contain an incomplete final tool batch and are not claimed
to be resumable sessions. History contains source and arguments and is excluded
from the result representation; it is not a safe log or trace-export payload.

Added OpenRouterAPIError and OpenRouterProtocolError as RuntimeError subclasses
in the client so orchestration can classify failures without matching error
strings. Existing text interfaces, request bounds, return values and error
messages are retained; RuntimeError handlers remain compatible. HTTP failures
are API errors even if their error body is malformed. Malformed successful
responses and truncation are protocol errors. Transport exceptions remain
handled as API errors by the loop. Raw exception messages are not included in
run results. Argument decoding/allowlisting occurs in orchestration; the client
retains its previously approved structural response checks without decoding
argument JSON or activating tools.

The loop returns data without printing a terminal summary. The upcoming,
separately approved CLI task will present the required limit/count/stop reason;
no CLI mode or Respan code is included in task 4.

Executed `.venv/bin/python -B -m unittest discover -s tests`: all 174 tests passed
(150 existing and 24 new in `tests/test_tool_loop.py`, plus subtests). Coverage
includes the complete approved read/patch/final cycle, exact message history and
IDs, multiple calls, recoverable errors, cancellation, missing/duplicate IDs
before dispatch, limits 1/N, repeated requests/errors, HTTP/network/preflight
failures and counts, malformed/truncated replies, plain replies, external edits,
approval overrides, interruption and preservation of earlier patch outcomes.
HTTP, credentials and user input were mocked; real FilePatch/Git handled only
temporary fixtures. No generated Python was executed.

Also executed a local mocked demo with a three-call limit. Its content-free
summary was: assistant read_file (read_1) -> tool success (read_1) -> assistant
apply_diff (patch_1) -> tool success (patch_1) -> assistant final. Result: limit 3,
calls 3, stop model_finished, patch_applied true, patch_cancelled false. Approval
was mocked in this test demonstration. This is offline integration evidence,
not a live model or Respan trace. No demo source modification, real API call,
commit or push was performed. Implementation commit reference remains none.

## Task 5 Implementation and Verification (2026-11-23)
Before task 5, reran all 174 tests and checked task 4 coverage for exact IDs,
multiple calls, limits 1/N, protocol failures and cancellation. No material gap
was found. The task 4 KeyboardInterrupt handler was a new, narrow translation of
Python's existing interruption into `user_interrupted`; it did not add a cancel
service, signal handler or resumable session. Task 5 does not expand it.

Added `--mode tools` and positive `--max-model-calls` (default 5) to the existing
CLI. The entered request still comes from `You >`, model from `--model` and root
from `--workspace`. This separate branch delegates directly to `run_tool_loop`
and does not read or capture any demo file before the model requests a tool.
The default whole-file branch, diff branch and their diagnostic/error behavior
remain unchanged. `--diagnostics` with tools mode is explicitly rejected rather
than saving a raw conversation or misleading single-response diagnostics.

Added an optional `on_tool_event` observer to `run_tool_loop` for live CLI
progress. It reports requested tool name before execution and a result status
and optional controlled error code after recording the tool result. It receives
no arguments, IDs, source content, diff or raw history; unknown names are labeled
`unknown_tool` rather than echoing untrusted strings. The observer does not
approve patches or choose execution. No observer means the previous loop
behavior is preserved. The CLI formats events; the loop owns history/dispatch,
and FilePatch still owns Preview and explicit approval.

The CLI prints limit, attempted call count, stop reason, whether any patch was
applied/cancelled and a reminder that behavior is untested after an edit. On a
call-limit stop it explains that final tool results were not sent onward. An
invalid workspace returns a fixed setup error and zero-attempt summary. Empty
requests retain the existing no-request behavior and do not start a loop.
No raw final assistant prose or conversation content is printed. Tools-mode
model/workspace labels are redacted and escaped before display; legacy labels
remain unchanged. Existing FilePatch redaction remains active on Preview.

Executed `.venv/bin/python -B -m unittest discover -s tests`: all 190 tests passed
(174 existing and 16 new in `tests/test_cli_tools.py`, with additional subtests).
The new tests run the real CLI/loop/tools chain with mocked HTTP, fake
credentials, mocked user input and real FilePatch/Git on temporary fixtures.
They cover request/result presentation before Preview, approval, cancellation,
limits, API/protocol errors, forbidden external reads, no initial source read,
user-only root selection, no automatic approval override, redacted Preview and
labels, suppressed sensitive error/model prose, missing key/workspace, invalid
limits, diagnostics compatibility and existing loop interruption reporting.
All whole-file/diff regression tests passed. Updated README usage and remaining
scope. No real API call, generated-code execution, Respan integration, main-demo
modification, commit or push was performed.

## Approved Tools Output Budget (2026-11-26)
The student approved increasing only ask_model_with_tools to 6000 output tokens
for the RoutePlanner integration. Added TOOLS_MAX_OUTPUT_TOKENS=6000 while keeping
MAX_OUTPUT_TOKENS=3000 for ask_model, whole-file generation and diff generation.
No call-loop, request timeout, retry, tool or approval behavior changed. The live
experiment retains four full-run calls and one limit-run call; no live call was
made here. ADR 008 records the approved RoutePlanner JSON field names and scope.

Executed `.venv/bin/python -B -m unittest discover -s tests`: all 214 tests passed
(213 previous plus one new regression comparing actual request budgets across
tools/whole-file/diff). Updated the tools payload test and follow-up loop assertions
to require 6000. OpenRouter/Respan and Docker calls were mocked; generated Python
was not executed. README and the integration procedure reflect the approved
budget/contract. No key read, demo change, API call, commit or push was performed.

## Approved Patch Failure Diagnostics (2026-11-26)
Following a live run where patch_failed concealed the reason from the terminal,
the student authorized a narrowly scoped diagnostic improvement. The earlier
run's diffs/stages were not saved; this change cannot identify its cause later.

Keep the existing status/code/message/stage result shape and patch_failed code.
WorkspaceTools now fills message through patch_failure_reason in diagnostics.py,
using FilePatch's exception, stage and already captured git_stderr. The shared
formatter passes known fixed validation/syntax/Git availability/timeout messages
or derives safe stage/filesystem reasons. Git stderr is classified into controlled
messages with numeric diff/source line positions where recognized, never echoed
as raw text. Up to three distinct Git reasons are returned, with bounded message
length and the existing two-key/credential redactor applied last. Unknown details
fail closed rather than exposing paths, source excerpts or environment data.
The known-message allowlist must be reviewed if FilePatch changes its messages.

The loop's terminal observer now receives the same safe stage/message already
sent in the tool result. CLI displays them after the existing status/code line.
Source-change results also display their existing fixed reason. Trace lifecycle
fields and tracing.py are unchanged: diagnostic text/stage do not reach Respan.
FilePatch's patch checking/application, recount, preview, approval and publication
are unchanged. No new files/logs/diff archive are written by the runtime, and no
model-call or output-token limit is changed.

Executed `.venv/bin/python -B -m unittest discover -s tests`: all 227 tests passed
(214 prior plus 13 new diagnostic tests with additional subtests). New coverage
uses real Git/FilePatch on temporary fixtures for malformed/context-mismatched
patches, header and Python syntax failures, and mocked Git application, filesystem,
replacement, missing-Git/timeout and approval-input failures. Tests verify unchanged
source on failure, known/unknown diagnostic sanitization, both configured keys,
private paths, source/environment content, identical model/terminal reasons and
unchanged metadata-only Respan payloads. A valid patch after failure still requires
explicit approval and completes within four model calls. HTTP and user input were
mocked; no generated Python was executed.

A captured test example (not the explanation of the historical live failure):
Tool result: apply_diff -> error (patch_failed)
Patch failure stage: git_check
Patch failure reason: Git: corrupt patch at diff line 6.
The model receives that same message in the existing JSON tool result with the
original tool_call_id. The earlier limit rule is unchanged: results of the last
permitted model call remain local when no subsequent request can be made.
No real API call, demo/evidence edit, commit or push was performed.

### Shared Unified Diff guidance (approved 2026-11-26)

The student approved extracting the detailed existing diff-mode rules and valid
patch example into `harness/diff_instructions.py`. Both diff-mode generation and
the tools system prompt now call `unified_diff_instructions`. The tool schema's
`diff` field adds a short format description referring to those system rules.

Alternatives were strengthening only the tools prompt (less extraction but rules
could diverge again) or supplying rules manually in the user request (no code
change but an unreliable default). A shared source prevents the guidance gap
without changing patch validation or conversation orchestration.

Plain diff mode still requests only a Unified Diff. Tools mode explicitly requests
native `apply_diff` calls with the patch in the `diff` argument; the no-Markdown
rule applies to that argument. Tools headers use the actual relative read path,
not the illustrative `path` placeholder. The example remains format-only.

The legacy diff prompt is byte-for-byte unchanged, verified against four
pre-extraction snapshots (empty source, final LF absent/present, Unicode/CRLF).
Mock HTTP tests check both transmitted prompts, all shared rules and the complete
example, distinct delivery instructions, schema description and unchanged token
budgets. Existing tests still check example applicability with real Git.
The prompt cannot guarantee valid model output; no claim is made about fixing
the historical live failures without a new authorized experiment.

FilePatch, validation, recount, approval, loop logic, limits and Respan are
unchanged. No live API call, demo/evidence edit, commit or push was performed.
Executed `.venv/bin/python -B -m unittest discover -s tests`: all 231 tests passed
(227 existing and four new shared-guidance tests). SHA-256 checks confirmed all
103 protected demo, experiment and patch/security/tracing files were unchanged.

### Supplemental structural failure feedback (approved 2026-11-27)

Three exact local captures demonstrated missing file headers and unprefixed hunk
lines. The approved change adds bounded, content-free hints to the existing
`patch_failure_reason` only after FilePatch has rejected a tools-mode patch.
The helper reports missing header formats, the first hunk's diff line number,
and up to 12 unprefixed hunk line numbers in one message. It never echoes source
lines or model-supplied paths. Existing redaction and the 600-character limit apply.

This is explanatory scanning, not a second validator: it does not interpret hunk
counts, match source, repair a patch, bypass Git or change any acceptance decision.
The existing `patch_failed` result, stage and sanitized message are forwarded to
both model and terminal. Respan continues receiving only existing metadata.

All three original captures were replayed locally without modification. They
remain rejected at the same stages, with unchanged source and no approval prompt.
Mock HTTP regression tests verify identical model/console hints and unchanged
trace privacy. Valid patches still require approval and use the original Git
check/apply calls with recount. Executed all 243 harness tests and all 13 temporary
capture-wrapper tests successfully, without live API calls or generated execution.
Prompts, newline handling, demo/evidence files, limits and tracing were unchanged.

### Explicit newline metadata and rejected-diff LF feedback (approved 2026-11-27)

The student approved adding `ends_with_newline` to successful `read_file` results.
It is computed from the captured UTF-8 content using `content.endswith("\n")`;
content is never normalized or reread. Empty files report false, LF/CRLF endings
report true, and a lone CR reports false. Tool arguments and error results do not
change. The tools-specific instructions now link this flag to the existing
`\ No newline at end of file` marker when a hunk includes the final source line.
The plain diff-mode prompt remains byte-for-byte unchanged.

After an existing rejection, supplemental diagnostics explicitly explain a
missing final LF in the diff itself, separately from the source's final newline.
They do not append LF, insert EOF markers or alter validation/approval decisions.
The existing error result and console forwarding carry the same filtered reason;
Respan, capture behavior and call/token limits are unchanged.

Executed all 248 harness tests and 13 temporary-wrapper tests successfully with
mock HTTP only. Regression coverage includes exact source and flag transmission
to the next model request, empty/LF/CRLF/non-LF content, the tools instructions,
unchanged legacy prompt snapshots, and both exact Qwen captures rejected with
the original Git errors plus the new LF explanation. All eight captured diffs
were also replayed against disposable baseline copies; none changed the source.
No live API calls, demo/evidence edits, automatic diff repair, commit or push.

### Tools-only terminal LF normalization (approved 2026-11-27)

**Context.** Exact live captures repeatedly ended a recognized diff line without
LF, even after explicit instructions and diagnostic feedback. The student approved
a narrow format normalization rather than further prompt-only retries.

**Considered options.** Keep strict input and rely on model retries (preserves the
original representation but spends calls on a transport-format detail); complete
one terminal LF only (chosen); or synthesize headers, prefixes, EOF markers or
source context (rejected because these can reinterpret the edit).

**Decision.** `WorkspaceTools.apply_diff` alone may append one LF after the normal
argument/read-snapshot preconditions. The input must contain a recognized unified
hunk header and end in a context/addition/removal line or the exact supplied
`\ No newline at end of file` marker. Empty/unrecognized input and strings already
ending in LF or CR are returned unchanged. No stripping, CRLF conversion, extra
blank line, EOF marker, header, prefix, indentation or code repair is performed.
This lexical recognition is not a second patch validator; FilePatch and Git retain
all acceptance decisions.

**Rationale.** Finishing a diff document line does not choose which source lines
are edited, nor decide the resulting source file's final newline. By contrast,
inserting an EOF marker can affect the latter and is outside this approval.
Existing Git recount remains responsible for hunk counts.

**Consequences and boundaries.** Capture still receives the original immutable
argument before tools processing. A fixed console notice reports normalization.
The same processed string goes to FilePatch, hence Git check, temporary apply and
the existing redacted preview; publication still requires explicit approval and
source-version rechecking. Diagnostics describe the processed string. Previous
whole-file/diff modes, FilePatch, prompts, model limits and Respan are unchanged.
Normalization cannot ensure that a patch matches the source or implements the
requested feature, and does not address the semantic errors in historical edits.

**Validation.** All 255 harness tests and 14 capture-wrapper tests passed offline.
A valid diff missing only terminal LF produced byte-identical output to both the
complete diff and legacy FilePatch, with identical processed Git inputs and preview
and one approval. Tests cover idempotence, CR/CRLF, unknown lines, existing EOF
markers, cancellation, source changes and exact original capture preservation.
All ten historical captures remain rejected with unchanged source: the four
missing-LF captures now fail on source context instead of truncated diff structure.
Existing failures remain failures; no EOF marker or edit intent was inferred.
Only disposable fixtures were edited; no live API call, demo/experiment evidence
change, commit or push occurred.

### Closure verification (2026-11-27)

The successful Qwen run performed read_file -> apply_diff -> explicit approval ->
model_finished in three model calls (ceiling four). A separate regular-CLI run
used ceiling one, executed read_file and stopped as call_limit without editing.
The limit copy remains identical to its original baseline. All earlier failed
and cancelled attempts remain recorded as failures/cancellations.

The student confirmed the successful Respan dashboard trace (three model calls,
two tool calls in order, displayed status 200). Twenty-one isolated behavior
checks/comparisons passed in 33 Docker executions. The exact verified bytes were
then promoted to the main demo with an original-byte backup and preserved mode;
four isolated smoke checks passed on that published version.

Final local verification: 255 harness tests and 14 wrapper tests passed. One
regression fixture selector was pinned to its original ten rejected captures:
collecting every future capture incorrectly classified valid later patches as
failures. This is test-data maintenance only; no harness implementation changed
during closure.

See [experiment closure](../experiments/milestone3/README.md) for provenance,
publication copies, security audit, failures, measurement limits and pending Git
approval. The route-count addition is delivered; full RoutePlanner remains a plan.
