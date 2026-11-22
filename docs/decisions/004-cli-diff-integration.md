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
`docs/experiments/milestone2/run-_ihg93of/report.json`. A successful diff preview
and the video recording remain pending; this commit does not mark all milestone
demonstration requirements complete.

Implementation commit: `7a48644fddff1ef797a66b8e8fa6736d866a99eb`.
