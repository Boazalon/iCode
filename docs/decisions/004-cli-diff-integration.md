# 004: Connect diff generation to the CLI using a captured source version

## Date
2026-11-21

## Status
Accepted through the student's explicit implementation request. The student
subsequently approved committing and pushing the saved Milestone 2 work.

## Context
Milestone 2 requires model-generated unified diffs, a preview, source-version
checks, and rejection of the entire edit on failure. ADR 003 provides the local
patch engine; the CLI still supports only whole-file replies. The student has
approved the mode flag, snapshot-first flow, existing patch safeguards, syntax
validation, and mocked integration tests.

## Considered Options
1. Add an explicit CLI branch using the existing `FilePatch` and `ask_model`:
   small and easy to review; duplicates only the choice of generation flow.
2. Introduce an editor strategy abstraction: useful for several editors later,
   but adds interfaces and indirection for only two modes now.
3. Retry or fall back to whole-file generation after a rejected patch: may recover
   some edits, but adds calls, cost, and unexpected writes; explicitly excluded.

## Decision
Add `--mode whole-file|diff`, defaulting to `whole-file`. Keep whole-file creation,
updates, and validation unchanged. Each invocation makes at most one model call;
there are no retries, automatic mode switches, or new dependencies.

In diff mode, construct `FilePatch(workspace, "factorial.py")` before contacting
the model. A missing or unsafe target stops the invocation before any API call.
Decode its captured `original_content` as UTF-8 without newline normalization and
send that exact source text and the user's request to `generate_unified_diff`.
Do not reread the workspace file to build the prompt. Non-UTF-8 source is rejected
before a model call, consistent with the existing UTF-8 workspace convention.

`generate_unified_diff` delegates to the existing bounded `ask_model` and requests
only a unified diff with `--- a/factorial.py`, `+++ b/factorial.py`, and surrounding
context lines, without Markdown or explanations. Pass the response unchanged to
the same `FilePatch.apply` instance. Do not parse the diff as Python.

Keep path restrictions, source byte comparisons, `git apply --check`, application
on a temporary copy, explicit `y`/`yes` approval, permission preservation, and
atomic replacement. After applying the patch to the temporary copy, parse the
reconstructed file's bytes using `ast.parse`. On syntax failure, raise a clear
message without source text or parser exception details, suppress the original
exception in displayed tracebacks, and remove the temporary copy. Show the
preview and ask for approval only after syntax validation succeeds. Check the
source again after approval before replacing it.

## Rationale
The model's input and the patch engine's baseline must be the same version.
Capturing once prevents a later read from silently supplying different contents.
Validating the reconstructed file checks Python syntax without executing model
output. A failed candidate never reaches approval or replacement, and its source
is not exposed in a syntax-error message or preview.

## Consequences
Git remains an external executable requirement with existing five-second process
timeouts. API calls retain the existing timeout, token bound, and response checks.
Syntax validation does not prove functional correctness or make execution safe.
The final source-check/replace interval remains optimistic concurrency protection,
not a filesystem lock, as documented in ADR 003.

Tests mock model/API responses and user input and use local Git only on temporary
workspaces. They cover default and explicit whole-file mode, approved diff edits,
cancellation, malformed patches, unsafe targets, concurrent edits, missing files,
exact captured source transmission, and syntax failures before approval. No demo,
backup, real OpenRouter call, or generated-code execution is part of this change.

Verification: `.venv/bin/python -m unittest discover -s tests -v` passed all
54 tests (40 existing and 14 added) on 2026-11-21. Syntax validation is tested
against the reconstructed bytes before approval; syntax-error output and
displayed tracebacks are checked for source/credential disclosure.

The controlled whole-file versus diff experiment was outside the original
integration request. It was subsequently approved, implemented, and performed
under ADR 005 using identical starting copies and the same model, request, and
behavioral checks. Metrics and the rejected live diff are recorded in
`docs/experiments/milestone2/run-_ihg93of/report.json`. At that implementation
commit, a successful diff preview and video recording were still pending. Later
approved integration evidence is recorded below; video recording remains pending.

Implementation commit: `7a48644fddff1ef797a66b8e8fa6736d866a99eb`.

## Approved Git recount extension (2026-11-22)

### Context
The unchanged model response from `run-gj7a7sap` declares hunk counts of 7/8,
but its body contains 10/10 old/new lines. A separate local experiment reproduced
`corrupt patch at line 16` with ordinary Git validation, then successfully checked
and applied the exact same response using `--recount` on a temporary copy. The
result differed only in the requested negative-input message and passed all four
isolated Docker checks. Evidence is retained in
`../experiments/milestone2/local-recount-0_szmt7_/results.json`.

### Considered options
1. Continue strict rejection: simplest policy, but rejects otherwise applicable
   edits solely because the model miscounts lines.
2. Use Git's `--recount` consistently for check and application: one shared command
   change, no new parser or dependency, and unchanged response text.
3. Rewrite hunk headers in Python or request model repair: adds parsing complexity
   or model calls and cost; neither is needed for this verified case.

### Decision and rationale
The student explicitly approved option 2 after reviewing the local experiment.
Add `--recount` to `FilePatch._git_apply` for both `--check` and application.
Git infers hunk counts from the body; iCode does not rewrite the response, fix
line prefixes, append newlines, or introduce retries or fallback modes. The
original response continues to be used for Git, preview, and diagnostic retention
(with secrets redacted only in display/documentation copies).

This supersedes only the earlier no-recount policy in ADR 005's diagnostic
extension. Historical decisions and experiment failures remain historical records;
the original comparison is not reclassified as successful.

### Consequences and limitations
Retain target/header restrictions, source byte checks before validation and after
approval, temporary-copy application, candidate checks, Python syntax validation,
preview, explicit approval, permissions, atomic replacement, and process timeouts.
No generated code is executed by the patch mechanism.

Recount deliberately broadens acceptance of incorrect hunk counts. It does not
prove intent or functional correctness: a synthetic unwanted edit passed Git and
Python syntax in the local experiment, whereas mismatching context was rejected.
Review and behavioral tests remain necessary; approval is still required before
publication. Git can locate matching context at an offset, so hunk coordinates
are not an independent identity check. Existing byte snapshots protect the source
version, with the previously documented final check/replace race unchanged.
The assignment requires applicability and source-version checks, not this specific
Git option; recount is an approved engineering choice, not a lecturer requirement.

### Verification
All 109 unit tests passed using
`.venv/bin/python -B -m unittest discover -s tests -v`.
Five new tests cover exact response transmission to both Git commands and preview,
incorrect counts, incorrect context, cancellation, review rejection despite valid
Git/Python, and unchanged saved model responses in the comparison path. Existing
malformed-response tests now use genuinely invalid syntax/prefixes or missing final
LF rather than count-only errors. Existing safety regressions also pass.

New implementation evidence is recorded separately in
`../experiments/milestone2/recount-regression-2026-11-22.txt`.
API/Docker calls were mocked in this unit run; real Git used temporary fixtures.
No live API call, Docker run, commit, or push was part of this implementation.
Commit reference: pending explicit authorization.

## Successful improved-FilePatch integration (2026-11-22)

Following separate explicit approval, replayed the exact saved model response
from `run-gj7a7sap` through the actual updated `FilePatch.apply`, starting from
a fresh byte-identical baseline copy. This was not a new model call. Header,
source-version, recount applicability, temporary application and Python syntax
checks passed. Before publication, compared the temporary result bytes against
the baseline with only the approved error-message replacement. Preview retained
the original response, including its inaccurate hunk counts. The process paused
until the student explicitly approved; FilePatch then rechecked and atomically
replaced only the separate demonstration copy.

All four Docker checks passed: `-3` returned the negative value on stderr with
exit 1; `5` printed `120`; `5 --verbose` printed the existing steps and `120`;
`0` printed `1`, with exit 0 for those three checks. Full outputs, exit codes,
isolation settings, elapsed time and referenced historical usage are saved in
`docs/experiments/milestone2/integration-filepatch-recount-jjdy9mbb/`.
The main demo and 84 protected prior/code files were verified unchanged.

This proves the saved AI-response-to-approved-edit path with recount. The
original comparison remains a failed diff edit with its original measurements;
the integration is neither a replacement comparison nor new API usage. No code
was hand-repaired, no new model call was made, and no commit/push was performed.
