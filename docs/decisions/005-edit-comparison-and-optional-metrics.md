# 005: Compare edit formats with optional response metrics

## Date
2026-11-21

## Status
Accepted by the student. Implementation and mocked tests approved. The student
explicitly authorized the first two-call live comparison and isolated Docker
execution on 2026-11-22. The student subsequently approved committing and pushing
the saved implementation and experiment evidence. Further live runs require
separate authorization.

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
