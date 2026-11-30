# 007: Export minimal Respan traces separately from direct OpenRouter calls

## Date
2026-11-22

## Status
Policy update (2026-11-29): [ADR 010](010-bounded-code-discovery-and-search-traces.md)
adds the student-approved narrow exception for automatic, bounded, filtered
`search_text` evidence. The content-free policy below remains in force for all
other tool content. Historical approvals and verification below are preserved.

Accepted by the student. The initial checkpoint authorized documentation only.
The student subsequently authorized task 6 implementation and mocked tests.
Tracing is implemented and verified offline. The student subsequently performed
the authorized live demonstrations and confirmed the successful trace in the
Respan dashboard on 2026-11-27. This updates the earlier offline-only checkpoint;
no additional API call was made during closure. Commit/push remain unapproved.
Implementation commit reference: none.

## Context
Exercise 1, Milestone 3 requires following a model call and its tool call in
Respan while the harness continues to call OpenRouter directly. Respan must use
its own key. Keys and sensitive data must stay out of traces and demonstration
artifacts. The existing client uses `requests`; diagnostics already redact the
configured OpenRouter key and some recognizable credential patterns.

The bounded tool loop is specified in
[ADR 006](006-native-tool-calls-and-bounded-loop.md). Observability records its
actions; it must not become another model gateway or control tool execution.

## Considered Options
| Option | Advantages | Disadvantages and suitability |
| --- | --- | --- |
| Explicit REST export using existing `requests` | No new dependency; clear destination, credentials and allowlisted data | The harness maintains payloads, identifiers and error handling. Selected for this small integration. |
| Respan tracing SDK with explicit spans | Handles more export/context details; suitable as tracing grows | Adds dependencies and configuration; captured content still requires explicit privacy controls. |

Routing model requests through the Respan gateway is outside the alternatives:
it would not satisfy the assignment's direct-OpenRouter requirement.

## Decision
### Separate request paths and credentials
Keep all model requests directed to the existing OpenRouter chat-completions
endpoint using only `OPENROUTER_API_KEY` for authentication. Send tracing data
separately to Respan's logging API using only `RESPAN_API_KEY`.

Plan a small `harness/tracing.py` component using `requests`. Collect a workflow
root record, one span per model attempt and one per tool invocation. A span is
a record of an operation; a shared trace ID groups the run's spans. Use unique
span IDs, parent relationships and the original tool-call IDs to connect model
requests to tool actions. A tool record must identify the model attempt that
requested it; do not invent model requests or tool results for tracing purposes.

Send the collected records in one bounded bulk logging request at run completion,
including error/limit exits where possible. Use the documented
`/api/request-logs/bulk/` endpoint and inspect item-level errors as well as HTTP
status: HTTP success alone does not establish complete ingestion. Do not add
automatic retries, extra model calls, background infrastructure or a new storage
system. A short tracing timeout must bound export delay.

### Minimal data policy
Build trace payloads from an explicit allowlist, not a copy of request/response
objects. Allowed data is limited to run/span identifiers, call sequence, model
and tool names, original `tool_call_id`, approved relative target path, timings,
outcome/error codes, configured call limit, attempted call count, stop reason,
and tokens/cost when actually reported. Link spans without exporting source
content. Missing usage remains unavailable; do not invent measured costs.

Do not export file contents, full or partial diffs, prompts, full conversation
messages, raw tool arguments/results, model response bodies, authorization
headers, environment dumps, absolute local paths or free-form exception text.
Use controlled outcome/error codes rather than copying provider errors.

Extend `harness/diagnostics.py` to redact both configured keys in display and
documentation copies. Apply redaction recursively to allowed string fields
before export as defense in depth. Redaction does not alter live model messages,
tool arguments or the diff supplied to `FilePatch`. Do not use automatic
instrumentation that captures raw inputs/outputs.

Document the separate empty `RESPAN_API_KEY` setting in `.env.example` and
usage in `README.md` during implementation. Never read or expose `.env` contents
for this work. Tracing applies to the new tools mode; earlier modes retain their
existing behavior and do not acquire a Respan-key requirement.

### Failure reporting and verification boundary
Missing Respan configuration, timeout, rejected credentials, ingestion failure
or partial rejection must be visible as a separate tracing outcome. Such a
failure must not repeat a model call, rerun a tool, approve a patch or undo an
approved edit. Report editing, loop termination and tracing status separately.

A missing key disables export with an explicit report; it does not count as
successful tracing. An API acceptance response is not sufficient evidence of a
usable trace: Milestone 3 tracing remains unverified until the model/tool
relationship is observed in Respan during a separately authorized live demo.

## Rationale
The explicit exporter fits the current synchronous CLI and uses the installed
HTTP library. It keeps provider credentials separated and prevents accidental
disclosure by omitting content at payload construction. Linked operation metadata
is enough to follow a model call and tool call for this milestone.

## Consequences
- The project maintains the logging schema and must test ingestion failures,
  including partial success, without leaking service responses or credentials.
- Content-free traces cannot explain the semantic quality of a diff. Local
  redacted Preview and explicit human review retain that responsibility.
- Redaction is not a universal secret detector; data minimization is the primary
  safeguard. Use a non-sensitive demo workspace and request.
- End-of-run export can lose buffered records on abrupt process termination.
  Durable queues, retry delivery and crash recovery are outside this milestone.
- Trace export adds bounded latency but does not consume the model-call budget.
- No new Python dependency is needed. The initial checkpoint authorized
  documentation only; the later task 6 implementation is recorded below.

## Required Verification
These checks define the verification requirements. Offline results are recorded
below; student-reported live dashboard verification is recorded in the closure
section at the end of this ADR:
- Mock both HTTP destinations with distinct fake keys; assert OpenRouter
  receives only its credential and Respan receives only its credential. Disable
  dotenv loading in tests and make no real network calls.
- Validate a shared trace ID, distinct span IDs, parent links, model/tool
  correlation, original tool-call IDs, ordering, durations and final summary.
- Put recognizable fake secrets and sensitive markers in prompts, file contents,
  diffs, tool results and exceptions. Assert none appear anywhere in the
  serialized export or displayed tracing errors, including nested values.
- Verify both configured keys are redacted without mutating actual model/tool
  inputs or the patch applied by `FilePatch`.
- Test missing key, timeout, network error, rejected credentials, HTTP failure,
  malformed acknowledgement and bulk partial failure. Each must report tracing
  failure without repeating calls/tools or changing edit outcomes.
- Verify export on normal completion, call-limit and error exits; tracing HTTP
  attempts must not increment the model-call counter. Preserve legacy behavior.
- Later, with separate live-call authorization, observe a factorial demo trace
  in Respan and match its model/tool IDs and outcomes to the terminal. Use a
  separate free account/key; hide account details and credentials in recordings.

## References
- Official assignment: `../assignment/Assignment _2.pdf`, pages 1 and 3.
- https://www.respan.ai/docs/apis/spans/create-span
- https://www.respan.ai/docs/apis/spans/create-spans-in-bulk
- [ADR 006](006-native-tool-calls-and-bounded-loop.md).

## Task 6 Implementation and Verification (2026-11-23)
Reviewed the current official Create a span and Create spans in bulk pages before
implementation, without sending an API request. The bulk endpoint accepts
`{"logs": [...]}` with at most 500 rows and reports `success_count`, `error_count`
and indexed `errors`. A successful HTTP status can represent partial acceptance.
Create a span documents model, type, trace/parent linkage, metadata, timestamps,
latency and optional token fields, with input/output optional. The official
Span Attributes reference also describes caller-provided `unique_id` and
`span_unique_id`. These IDs are supplied consistently to identify rows and
links; actual server interpretation and dashboard grouping remain explicitly
part of the unperformed live verification, not proven by mocks.

Added `harness/tracing.py` with RunTrace and immutable TraceExportResult. The
collector receives only allowlisted lifecycle events from the loop, never its
history, request, source, diff, raw results, exceptions or credentials. It creates
one workflow root, one chat span per attempted model call and one tool span per
requested tool. Model/tool spans are siblings under the root; tool metadata
contains the requesting model's span ID, round and original safe tool-call ID.
This expresses causality without claiming that a tool executed inside an HTTP
call that already ended. All spans have generated IDs, real UTC timestamps and
monotonic durations. The model label is the selected model, not an assertion of
the responding provider's identity. Root metadata includes the limit, actual
attempt count and controlled stop outcome. `status_code` uses operation-level
success/failure classification, not a claim of the provider's exact HTTP code.
Cancellation and interruption remain explicit metadata outcomes.

The existing optional metrics now also capture validated `prompt_tokens`; tracing
exports these and the already available completion counts only when reported.
No extra provider request or cost estimation is introduced. Preflight failures
remove the provisional model span, so a zero-attempt run has only a root.
Interrupted operations get closed timing and a user_interrupted outcome.

The loop always returns its edit/stop result independently of tracing. Lifecycle
recording exceptions are isolated; recording failure prevents export and returns
`recording_error`. End-of-run export uses the fixed Respan bulk URL, a separate
RESPAN_API_KEY, a five-second requests timeout and no redirects/retries. Missing
key returns disabled/missing_key. HTTP, timeout, network, malformed JSON/counts,
partial rejection and oversized batches return separate controlled outcomes.
An oversized trace reports too_many_spans rather than silently claiming complete
delivery; only up to 500 rows are retained for export. No raw acknowledgement
errors are displayed. CLI prints a separate warning or the accepted trace ID with
dashboard verification still pending. Whole-file/diff do not export traces.

Payload construction excludes source/arguments, all paths, raw messages and raw
tool-call objects. Unknown tool names use a fixed marker. Model labels and call
IDs must fit a restricted identifier pattern or are replaced by omission markers;
accepted values are redacted without mutating local history. The shared redactor
now covers both configured API keys, including Preview/documentation copies.
Recursive export redaction provides a second safeguard. It is not a universal
detector for secrets disguised as otherwise valid labels; use non-sensitive demo
inputs as already required. API credentials occur only in authentication headers
to their respective service and never inside the exported JSON.

Updated `.env.example` with an empty RESPAN_API_KEY and README with separate-key
setup, the existing tools command, format references, privacy policy, failure
behavior and live-verification limitations. No new dependency was added.

Executed `.venv/bin/python -B -m unittest discover -s tests`: all 213 tests passed
(190 existing and 23 new in `tests/test_tracing.py`, plus subtests). Tests cover
shared trace IDs, unique span IDs, causal model/tool links, original call IDs,
multiple rounds/tools, timestamps/durations, reported/missing usage, normal and
limit stops, API/protocol errors, cancellation/interruption, no fake preflight
model span, destination/key separation, nested redaction and content omission,
missing key, timeout/network/HTTP failure, malformed/partial acknowledgements,
batch size bounds, isolated internal recording/export failure and CLI reporting.
Approved edit bytes and model counts remain unchanged when export fails.

Executed a separate mocked local demo on a temporary fixture: root plus three
model spans and two tool spans. read_1 linked read_file to model round 1; patch_1
linked apply_diff to round 2; round 3 finished the conversation. Mock ingestion
accepted six spans. No prompt/source/diff appeared in its displayed metadata
summary. Approval was mocked and no generated Python was executed. This is not a
live Respan trace. No real OpenRouter/Respan API request, main-demo modification,
commit or push was performed. Implementation commit reference remains none.

Live verification still must confirm separate credentials, actual acceptance of
content-free records and custom span identifiers, grouping/links and visibility
in the Respan dashboard, using the actual selected model's native tool calls.
Task 7 requires the student's next explicit approval.

## Live Dashboard Verification and Closure (2026-11-27)

Successful trace: `1b72a62b75cb4863991c32fbe28c6190`. The student confirmed in
the Respan dashboard that it displayed three OpenRouter calls and two tool
invocations (read_file then apply_diff) in the correct order, with status 200.
This is an explicitly attributed student observation, not inferred from ingestion
acceptance. No screenshot was supplied or fabricated and no extra API query was
performed. The underlying export structure still uses the links described above.

Separate limit trace: `e2db13c938144289a519dbbfb62e2f29`. The saved CLI evidence
confirms one model call, one read, call_limit and no patch. Ingestion was accepted;
separate dashboard confirmation of this limit trace was not reported.

See [recorded observation](../experiments/milestone3/run-pNeIRP/closure-zkl7wkmr/respan-dashboard-verification.json).
Displayed status 200 and correct trace order do not establish demo correctness;
independent Docker checks supply that evidence. Live token usage, actual cost and
course-balance measurements were not retained in these artifacts and remain
unavailable rather than estimated as measurements.
