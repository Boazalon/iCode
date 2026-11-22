# 005: Compare edit formats with optional response metrics

## Date
2026-11-21

## Status
Accepted by the student. Implementation and mocked tests approved. The student
explicitly authorized the first two-call live comparison and isolated Docker
execution on 2026-11-22. The student subsequently approved committing and pushing
the saved implementation and experiment evidence. Further live runs require
separate authorization.

Current policy clarification (2026-11-22): the later, explicitly approved recount
extension in ADR 004 supersedes the no-recount restriction recorded historically
below. Response text is still not rewritten. Original experiment reports retain
their original success/failure classifications and measurements.

## Context
Milestone 2 requires identical starting files, the same request and model, the
same behavioral test, and a row per edit format with test results, total output
tokens, elapsed time including retries, and reported cost. A failed patch must
remain a failed edit even when tests pass. The client currently returns text only.

## Considered Options
1. An optional metrics parameter: preserves existing string return values and
   callers; the supplied object is updated explicitly, including on failure.
2. A structured return value for every call: more explicit, but changes existing
   callers and tests unnecessarily for this experiment.
3. Manual measurements: less code, but harder to reproduce and easy to omit.

## Decision
Keep client return values unchanged. Add optional `ModelMetrics` parameters to
the model and generation functions. Capture reported completion tokens, USD cost,
and model before validating the choice, retaining metrics on truncated or invalid
replies. Missing or malformed metrics remain unavailable, never estimated. No
extra API calls are made to retrieve metrics and no retries are introduced.

Add a separate `experiments.compare_edits` script. It uses the existing generation
functions and `FilePatch`, not a new tool loop or a CLI test-running feature.
Capture one UTF-8, LF source file and create both experiment copies before any
model call. Use the same fixed request to add `--help`, the same explicit model,
the same 3000-token budget, and at most one call per format (two total). Reject
OpenRouter router IDs. Record reported model identities and whether they match;
do not claim a fair success when different reported models were used.

Require an existing Docker image and available Git before model calls. Run the
same four checks on each saved result: `--help`, `5`, `5 --verbose`, and `-3`.
Generated Python runs only in disposable Docker containers: no network, clean
environment, non-root user, read-only file/root, dropped capabilities, resource
limits, and five-second execution timeout. Unit tests mock Docker; they do not
run generated code. Retain explicit unverified statuses on execution failures.

Measure edit time from generation through validation/publication, before Docker
testing, subtracting only the measured interactive approval wait. Preserve normal
preview and confirmation by allowing an optional confirmation callable in
`FilePatch.apply`; its default still uses `input`. There are no automatic approvals.
Report zero retries explicitly. A failed/cancelled edit cannot become successful
because behavioral tests pass on the unchanged file.

Save baseline, both versions, the shared request, checks, metrics, and a JSON
report in a new run directory under `docs/experiments/milestone2`. Do not overwrite
earlier runs or modify the original demo or backups. Sanitize recorded errors;
never save headers, environment dumps, or raw API responses. Print `unavailable`
for missing measurements, including a legitimately unknown model identity.

## Rationale
This implements the instructor's controlled experiment while retaining existing
interfaces and safeguards. A separate experiment keeps Milestone 4's test tool
out of the harness. Both success and failure records remain reviewable.

## Consequences
The optional parameter has a documented mutation side effect. Each format has
one attempt; retry-inclusive time currently equals its single-attempt time.
Human approval and behavior-test time are recorded separately from edit time.
Docker startup/image availability is checked before spending model calls. An
explicit model ID cannot eliminate provider variability; reported identities are
retained. CRLF support remains outside this focused change. First live measurements
are now recorded; the student confirmed checking the course balance both before
and after the run. The video demonstration remains pending.
Implementation and experiment commit: `7a48644fddff1ef797a66b8e8fa6736d866a99eb`.

Verification: `.venv/bin/python -B -m unittest discover -s tests -v` passed
all 77 tests on 2026-11-21 (54 existing and 23 added). OpenRouter and Docker
were mocked; real Git operations were limited to temporary fixtures. The demo
and both Milestone 1 backups were verified unchanged. No live run was performed.

Live verification on 2026-11-22: 77 offline tests passed before execution. The
approved comparison used `baidu/ernie-5.5-flash-preview:free` for exactly two
calls, with no retries. Whole-file applied and passed 4/4 Docker checks; diff
was rejected as corrupt at line 12 and its unchanged copy passed 3/4 checks,
failing the requested `--help` behavior. Both responses reported the requested
model and zero cost. The original demo and rejected diff copy matched the saved
baseline exactly; both Milestone 1 backups were unchanged. No temporary
comparison containers remained. See
`docs/experiments/milestone2/run-_ihg93of/report.json` and the experiment README.

References:
- https://openrouter.ai/docs/api/api-reference/chat/send-chat-completion-request
- https://openrouter.ai/blog/announcements/smarter-charts-inline-svgs-and-live-usage-accounting/

## Approved diagnostic extension (2026-11-22)

### Context and considered options
The first live diff was rejected with `corrupt patch at line 12`. Its text was
not retained, so the precise cause cannot be recovered. Options considered were
stronger prompt instructions alone, stronger instructions plus response retention
and diagnostics, or automatic removal/normalization of response formatting.
The student approved stronger instructions plus diagnostic copies. No new model
call, live experiment, commit, or push is authorized by this extension.

### Decision and rationale
Specify unified-diff hunk headers, old/new line counts, line prefixes, exact
context/indentation, LF termination of diff lines, and the no-newline-at-EOF
marker in the prompt. Explicitly tell the model whether the captured source
ends with a newline, without changing the captured source text.

Keep Git as the patch parser. Do not strip Markdown, normalize line endings,
recount hunks, append a missing newline, or otherwise repair the model's reply.
Prompt instructions reduce ambiguity but cannot guarantee valid output.

Retain the exact text content in optional `ModelMetrics.response_text` before
response/finish-reason validation, including a truncated reply. Exclude this
field from the dataclass representation, clear it before each request, and keep
the unredacted text in memory only. The generation return value and patch input
remain unchanged. JSON response bodies, authorization headers, and environment
dumps are never diagnostic artifacts.

Move the existing credential redactor to `harness/diagnostics.py`, preserving
the client's existing `_redact_secrets` import name for its callers. The shared
helper writes `model-response.redacted.txt` using UTF-8 bytes, preserving all
whitespace and line endings except explicitly redacted credentials. This is a
documentation copy, not a replacement patch. Preview and displayed errors use
redacted copies as well. The exact model text still goes to `FilePatch.apply`
and Git, so redaction cannot change the proposed source edit.

Comparison runs save response copies in both mode directories before attempting
the edit. If generation is rejected, its available text is saved in the same
`finally` path. New report rows include `model_response_file`, `failure_stage`,
and redacted `git_stderr`. Recording failure stops the edit rather than silently
applying without diagnostic evidence.

For demonstrations, the existing CLI supports an opt-in `--diagnostics` flag.
It creates a unique `.icode-diagnostics-*` directory within the selected workspace
and saves the same response copy plus `diagnostics.json` with the request,
model, status, failure stage, Git message, and available metrics. Existing CLI
invocations do not create diagnostic directories. This reuses the current model,
patch, preview, and approval flow rather than introducing another editor.

`FilePatch.stage` identifies header validation, source checks, temporary-copy
creation, Git check/application, candidate/syntax validation, approval, permission
preservation, and replacement. `git_stderr` retains Git's failure text in memory;
only redacted copies are displayed or saved. These attributes report progress;
they do not change the validation or approval decisions.

### Consequences and verification
There is no new dependency, custom patch parser, retry, mode fallback, or generated
code execution. Stronger prompts alone would be a smaller change, but would not
resolve the loss of diagnostic evidence; normalization would obscure which output
the model actually produced. We retain strict rejection and improve observability.
Redaction covers the configured API key and the credential patterns already used
by iCode; it is not a universal detector for arbitrary secrets.

All 96 unit tests passed with mocked OpenRouter and Docker. Tests cover exact
response retention, truncated replies, malformed hunk counts/prefixes/final LF,
valid EOF markers, response saving before approval/rejection, stage/error
recording, credential redaction without changing patch application, and unchanged
source on failures. The original `run-_ihg93of` artifacts and measurements remain
unchanged. No claim is made that these prompt changes would have fixed that
specific missing reply or will guarantee the next model attempt succeeds.

Extension commit reference: pending explicit authorization.

## Approved prompt example and delimiters (2026-11-22)

Review of saved replies found repeated hunk-count errors despite correct abstract
counting instructions: the GPT-4.1 Mini error-message reply declared 7/7 lines
but contained 2/2; the Gemini negative-input reply began with declared 5/7 versus
actual 6/8 and omitted the final diff LF. Other replies passed Git but failed
logical review. These observations identify output defects, not a proven single
cause in the prompt or a guarantee that more instructions will fix them.

The student approved two prompt-only improvements: a complete, explicitly
illustrative diff with one removed line, one added line and one context line
(2/2), and separate BEGIN/END boundaries around the actual source and request.
The example uses `example.py` and explicitly forbids copying its path/content;
the required output target remains `factorial.py`. Wrapper markers and the extra
separator LF are explicitly excluded from source data. Source bytes represented
by the input string, indentation, blank lines, and EOF metadata are preserved.

This makes the format concrete and the data boundaries clearer without changing
Git validation, source-version checks, preview/approval, or response handling.
No generated diff is normalized or repaired, and existing run artifacts remain
unchanged. Automatic repair and model retries remain outside this approval.

Verification: all 98 unit tests passed. A new test captures the exact prompt,
extracts its example source/result/diff, runs real `git apply --check` and
`git apply` in a temporary directory, and compares the result bytes exactly.
A second new test checks boundary extraction for empty source, missing final LF,
LF, Unicode and CRLF without normalization. Existing CLI/comparison assertions
were adapted to the new diff prompt; whole-file prompts remain unchanged.
No model API call, generated-code execution, commit, or push was performed.

## Approved comparison scenario selection (2026-11-22)

The original comparison request and Docker checks are specific to `--help`.
The student approved an experiment-only extension for a controlled comparison
of adding the entered negative value to the existing CLI error message. Add
`--scenario negative-error`; omitting the option keeps the original `help`
request and checks. No harness or patch-engine change is required.

Each scenario defines one shared request and ordered check list. Both formats
are prepared from the same captured baseline before either model call, use the
same selected model and token budget, and receive that exact scenario request.
`negative-error` checks `-3`, `5`, `5 --verbose`, and `0`, requiring the negative
value and existing non-negative wording on stderr with exit 1 and no stdout.
Other checks require exact existing results, exit 0, and empty stderr.

New reports record the scenario and retain separate success, model-call count,
output-token count, reported cost, response copies, and edit/Docker durations
for each format. Add `total_elapsed_seconds` as edit plus Docker duration;
human approval wait is excluded and recorded separately. Retry count remains
explicitly zero; with no retries this includes the complete single attempt.
The terminal table also prints the new total. Historical reports are not rewritten.

Verification: all 104 unit tests passed, including six new tests for scenario
selection, shared sources/request/checks, CLI routing, invalid-scenario rejection,
new behavior assertions, and propagation into the Docker validation path. Existing
clock-controlled tests verify total duration and exclusion of approval wait.
OpenRouter, Docker execution, and approval are mocked; Git only processes test
fixtures in temporary directories. No live comparison, API call, generated-code
execution, commit, or push was performed. A live run requires separate approval.

## Final evidence distinction (2026-11-22)

The subsequently approved `negative-error` comparison is saved in
`docs/experiments/milestone2/run-gj7a7sap/report.json`. It made exactly two
GPT-4.1 Mini calls on identical baseline copies with the same request and checks.
Whole-file applied and passed 4/4 checks; diff failed Git with
`corrupt patch at line 16` and passed only 3/4 checks on unchanged source.
Whole-file/diff output tokens were 224/128, total edit-plus-Docker seconds
4.219/2.781, and reported USD costs 0.0005184/0.0005216. These measurements
are historical and have not been changed to reflect later improvements.

A separately approved model repair attempt also failed and remains recorded in
`repair-gpt41mini-42u6lxq3`. A subsequent local investigation demonstrated that
Git recount can accept the unchanged original comparison response. ADR 004
records the approved one-command change, regression tests and limitations.

The later `integration-filepatch-recount-jjdy9mbb` experiment replayed that saved
response through the actual improved FilePatch, including Preview, explicit
student approval and atomic replacement of a separate demo copy. All four
isolated Docker checks passed and retain full stdout, stderr and exit codes.
It made zero new API calls, generated zero new output tokens and incurred zero
new API cost. Historical model usage is a reference field, not attributed to
the local replay. This is integration evidence, not a new controlled API
comparison, and does not change either earlier failure record.

Final unit verification: 109 tests passed. Source, redacted diagnostic responses,
pre-approval review notes, final experiment records and Docker results remain
available for the video. Historical notes mentioning pending approval describe
that checkpoint; finalized experiment records establish the later outcome.
The current version still requires the student's commit/push authorization;
video recording remains pending. No Milestone 3 work is included.
