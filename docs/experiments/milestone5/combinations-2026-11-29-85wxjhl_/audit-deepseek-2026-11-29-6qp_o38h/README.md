# Read-only review of the unsuccessful DeepSeek combinations run

Date: 2026-11-29. No harness, demo, source, test, request or original preparation
record was modified. Only this new audit directory was written. No OpenRouter,
Respan or other external API was called. No fresh test/container run, commit or
push was performed during the review.

## Verified outcome
- Model: deepseek/deepseek-v3.2; **12/12 calls**, stop_reason=call_limit.
- Three apply_diff requests failed at git_check, with reported source hunk
  locations 20, 19 and 19. None reached Preview or publication. No patch/file
  creation was applied; no user cancellation was reported.
- One run_tests result in the original terminal log reported **31 passed,
  13 failed, exit 1**, consistent with the prepared red feature baseline.
  These are live-log results, not a newly executed review-time test result.
- Discovery tools succeeded. The final read_lines result was retained locally
  at the model-call ceiling without another request to consume it.
- Trace 95001e0d61b84f4bb12e571b423df1e3 has a terminal ingestion acknowledgement.
  The student supplied the same ID. No dashboard content/observation is claimed.

## Source/test/request integrity
All five prepared source/test paths and file SHA-256 values match experiment.json
and baseline exactly. The test manifest digest is unchanged. The original saved
request hash also matches; the complete request echoed in the original terminal
log matches request.txt exactly (1752 characters, excluding terminal newline).

The pasted attachment has a missing space in `Usethe`, while the original log
contains `Use the`. The original terminal log is the stronger exact-input
evidence; no request was corrected or rewritten during review. The attachment
is retained privately for provenance.

All 57 protected repository file hashes also match the prepared inventory,
including the harness, main demo and tests. This confirms before/after integrity,
not continuous operating-system monitoring. No workspace reset was necessary.

## What the Git failures establish
The patches passed the earlier tool/path/source checks and reached
`git apply --recount --check` against a copy of the captured source. Git could
not match their context to that source. The log does not report source_changed.
The existing terminal-LF normalization was reported for each rejected diff; it
does not repair source context, indentation or source EOF markers.

**The exact cause cannot be determined from the retained evidence.** Raw diff
arguments, target paths, hunk bodies and unsanitized Git diagnostics were not
captured by this run. Preview happens after Git validation, so the failed diffs
are absent from the terminal log. Respan intentionally does not export them.
There is no exact patch available for inspection or replay.

Relevant source facts, not a proven diagnosis:
- calculator.py has 18 lines and no final LF. Its docstring has existing spaces
  on otherwise blank lines 8 and 11.
- factorial.py has 44 lines and no final LF. Its lines 19–20 are existing
  non-negative input validation in the route-count branch.
- Missing/wrong copied context, whitespace changes, or a missing/misplaced EOF
  marker could cause context rejection. The logged line number identifies a
  failing hunk location, not the exact mismatched character or source filename.
- Hunk counts are already handled with --recount. An incorrect count or source
  line number alone is not established as the cause of these failures.

No parser, prompt, patch-engine or source fix is proposed or applied by this
read-only review. The evidence gap is recorded rather than filled with an
invented reconstruction.

## Preserved evidence
- Original log remains unchanged at ../logs/deepseek-terminal-TKPQ8Y.
- [Publication copy](deepseek-terminal-TKPQ8Y.redacted.txt) replaces the absolute
  repository root with `<REPO_ROOT>` and applies the existing credential redactor.
  It preserves CRLF and all other original bytes. The credential filter changed
  no additional text in this log.
- [result.json](result.json) records hashes, sequence/outcomes, scope and limits.
- inventory-before.json captures the prepared source/test/request/protected hashes
  for the final no-change check.
- private/pasted-terminal.original.txt is an exact mode-600 copy of the user's
  attachment, in a mode-700 ignored directory. Do not publish this raw copy.

Tokens, actual cost, elapsed time and course balance are unavailable; no values
are inferred from the model-call count or filesystem timestamps. The actual
12-call run is recorded separately from historical preparation metadata that
specified an eight-call ceiling. That original record is not rewritten.

## Prepared alternate-family retry
Use **openai/gpt-4.1-mini** from the OpenAI family, distinct from DeepSeek. It
previously ran in this project as a budget option; the historical M2 report
recorded USD 0.0005184 and 0.0005216 for its two separate one-call trials. Those
figures are historical measurements, not a quote for this task or a current
price guarantee. Current availability/pricing/tool support was not queried.

[retry-openai.sh](retry-openai.sh) prepares the ordinary CLI with the same
workspace, exact request file, tools, output limit, approval/testing behavior,
`stty -icanon min 1 time 0` wrapper and **12-call** ceiling. Only the model and
unique log prefix differ. An additional read-only precheck refuses changed
prepared inputs. The verified workspace is unchanged, so no reset/copy is needed.

Run from the repository root:

```sh
/bin/sh docs/experiments/milestone5/combinations-2026-11-29-85wxjhl_/audit-deepseek-2026-11-29-6qp_o38h/retry-openai.sh
```

At You >, paste exactly the request printed from request.txt without extra file
names, diagnosis or repair hints. Every accepted source edit still needs manual
approval. A unique mode-600 log is stored under the existing private ignored
logs/ directory. The command has been syntax-checked only, never launched.

This is an exploratory M5 retry, not M7: no hidden acceptance test or controlled
comparison has been prepared. Preserve either outcome and check course balance
before/after the actual experiment. Model cost/availability must be checked by
the student before spending budget if the historical information is insufficient.
