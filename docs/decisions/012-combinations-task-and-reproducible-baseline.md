# 012: Prepare a two-source combinations task with reusable visible tests

## Date
2026-11-29

## Status
The student authorized experiment/test/request preparation and promotion of the
verified source split, not implementation of combinations by Codex. The student
explicitly approved returning 0 when k > n. No API call, commit or push is
authorized. Feature implementation remains for a later iCode run.

## Context
The live structural split produced calculator.py for reusable factorial and
factorial.py for CLI handling. The final source passed the original 30 tests in
isolated Docker and was promoted without regeneration. Three exploratory runs
are retained separately, including the cancelled proposal and call-limit stops.

M5 next needs a filename-free request requiring work in two sources. M7 later
reuses that request and starting version to compare two model families, with an
extra acceptance input kept outside model access until both runs finish.

## Considered Options
| Option | Advantages | Disadvantages |
| --- | --- | --- |
| CLI-only checks | Exercise user-visible behavior | Do not require reusable calculation in the mathematical component |
| Mathematical API tests plus real CLI subprocess tests | Require reusable calculation and command routing in separate components | More subprocess tests increase the fixed-suite runtime |
| Treat k > n as an input error | Strict bounded input domain | Adds an exception for a well-defined count of zero |
| Return zero for k > n | Represents no possible selections; conventional counting behavior | Must distinguish this valid empty result from negative/invalid input |

## Decision
- Prepare the command `combinations n k` and a reusable mathematical function
  named combinations. Valid n/k are non-negative integers, including k > n,
  which returns 0 as explicitly approved. Zero selection and selecting all
  items return 1, including n=k=0. Results are exact integers.
- Successful CLI output is the number plus one newline, exit 0 and empty
  stderr. Negative values and non-integer text use the existing error wording
  on stderr, exit 1 and no stdout. Missing/extra arguments produce a usage
  message; exact usage formatting is not prescribed.
- Keep the two existing source components. The math component owns the reusable
  operation; the CLI parses and delegates. Tests exercise the math API directly
  and invoke the actual CLI with Python -I. The later source diff review must
  confirm both source files changed. No formula, algorithm or source solution
  is supplied to the agent.
- Add tests only to a separate experiment baseline and workspace. Leave the
  30 original tests byte-identical, including in the main demo. Preserve the
  mathematical edge-case coverage and use representative CLI subprocess checks
  to fit the existing five-second timeout. Do not change runner isolation,
  timeout, model loop or main demo to accommodate experiment preparation.
- Freeze baseline sources, visible tests and the English behavior-only request
  with hashes for later reuse. Keep metadata/evidence/logs outside model access.
  Request tool discovery and literal search before source edits. Each edit still
  needs manual approval and the existing automatic full-suite check.
- Do not create the M7 hidden acceptance test now. Before the actual M7 runs,
  author one new covered input outside prompts, both workspaces and search
  indexes; run it only after both model runs finish in the same isolated runner.
  Both model families must start from fresh identical copies of this pre-feature
  baseline and use the same visible suite, request, tools and call ceiling.

## Rationale
Direct math checks plus CLI checks make implementing everything in one source
insufficient. A behavior-only request lets the agent discover paths itself.
Keeping a pre-feature baseline outside the working copy prevents the future M7
comparison from starting with combinations already implemented. A limited
representative subprocess matrix keeps feedback within the existing runner.

## Consequences
- The main demo contains only the verified structural split; combinations is
  absent from all prepared source copies.
- The prepared suite is intentionally red until iCode performs the source edits.
  A passed legacy suite alone is not feature success.
- Visible tests are not exhaustive. A later hidden input tests generalization;
  no hidden-input value has been selected or exposed during this preparation.
- The new CLI branch must preserve all legacy behavior and Python -I imports.
- M5 and M7 remain incomplete; no live feature run or model comparison occurred.

## Verification
The original split workspace and promoted main each passed all 30 unchanged
tests in real isolated Docker, with exit 0 and cleanup_ok=true. All 431 harness
tests passed offline with dotenv disabled and actual HTTP blocked.

The first 26-test and intermediate 18-test preparation drafts exceeded the
unchanged five-second timeout; both unverified results are preserved. The final
focused suite has 9 direct math tests and 5 real CLI checks plus all 30 original
tests. It completed in Docker: **31 passed, 13 failed, exit 1, cleanup_ok=true**.
Every original test passed. The 13 failures belong to the missing new feature;
one generic new extra-argument check already passes under the old CLI.
No original assertion or timeout was changed and no source implementation was
introduced to obtain this expected red result. Test-selection history and draft
hashes are saved in the experiment's evidence/test-preparation.json.

Experiments and reproduction instructions:
[M5 index](../experiments/milestone5/README.md).
