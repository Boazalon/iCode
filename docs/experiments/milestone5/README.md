# M5 experiments

## Current verified multi-file result

The [2026-11-30 closure](combinations-lf-2026-11-30/closure-2026-11-30/README.md)
records the successful filename-free combinations task: two approved iCode edits,
31→40→44 passing visible tests, 12/12 calls and Verification: passed at call_limit.
The exact two-source result and unchanged 44-test suite are promoted to the main
demo. Independent Docker replay/main verification passed; all 465 Harness tests
passed. The student confirmed dashboard and Raw trace evidence: search_result
has matches=[], truncated=false, skipped_files=0; outcome=success,
feedback_in_model_request=true and reported status_code=200. This verifies empty
feedback delivery, not a matched source excerpt. A later student-provided Raw span
and screenshot verify five nonempty displayed matches on earlier failed trace
bdcd1167edad495199d691e1b0271e82, truncated=true and feedback_in_model_request=true.
The closure keeps both runs distinct; search evidence is prepared, while final
video and Git saving remain outstanding. No M6 or M7 run has started.

The clean pre-feature final-LF baseline remains preserved for fresh M7 copies.
Use [its manifest](combinations-lf-2026-11-30/closure-2026-11-30/m7-baseline-manifest.json),
not the promoted main or used successful workspace. Historical failures and
baseline versions remain unchanged. The path-neutral
[LF preparation notes](combinations-lf-2026-11-30/README.public.md) are historical;
the original machine-specific notes stay local.

## Earlier preparation and structural evidence

## Verified structural split

The student used iCode to create a reusable calculation module and replace the
old inline function with an import in the CLI. Three exploratory runs, including
two call-limit stops and a cancelled patch, are preserved in the
[split closure](split-demo-2026-11-29-2pl7m4t0/closure-2026-11-29-k4t9k3tg/README.md).
The exact final two-file version was independently verified with unchanged tests
(30/30 in Docker) and promoted to demo_workspace with an original-byte backup.

This is not the complete filename-free M5 demonstration: the later continuation
requests named files and prescribed an import fix. The next experiment adds the
combinations command to both source files through iCode, using a new workspace,
visible tests and a behavior-only English request. The same frozen request and
baseline can later be reused for M7 with an extra hidden acceptance test and two
model families. No model call or M7 comparison was made during preparation.

## Prepared combinations task

[Experiment and launch instructions](combinations-2026-11-29-85wxjhl_/README.md):
two unchanged split sources, all 30 original tests and 14 new visible tests in
separate identical baseline/workspace copies. The English request names no file
and supplies no source code. Direct math API checks plus real CLI checks require
the operation and dispatch to be added in both source components through iCode.

The final prepared suite completed in Docker with 31 passed/13 expected feature
failures, exit 1 and successful cleanup. All original 30 tests pass. The first
larger test drafts timed out; those unverified results remain preserved. No
combinations function or command was implemented by Codex. The student-approved
k > n behavior is 0. See [ADR 012](../../decisions/012-combinations-task-and-reproducible-baseline.md)
for the contract and future M7 comparison boundary.
