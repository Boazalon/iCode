# 014: Use final-LF demo sources and a separately frozen experiment baseline

## Date
2026-11-30

## Status
Accepted by the student's explicit approval after the focused review with Astra.
Only two final LF bytes, a new experiment baseline, local capture preparation,
documentation and offline verification are authorized. No Harness/test changes,
model calls, commit or push. Implementation commit: none.

## Context
Both captured DeepSeek diffs in recovery-capture-pzkkucg7 failed because their
old-side final context line implied LF while calculator.py ended without LF.
Adding one LF to a disposable source copy allowed both unchanged diffs through
the existing strict editor. The independent review and Docker comparisons
confirmed identical Python syntax trees and test reports for the LF-only change.
The second source, factorial.py, also lacked final LF. ADR 012 froze the old
pre-feature sources for experiments; those records must retain their meaning.

## Considered Options
| Option | Advantages | Disadvantages |
| --- | --- | --- |
| Keep old source bytes and add more EOF recovery instructions | Identical old experiment input | Model already ignored the existing EOF instruction and explicit metadata |
| Add final LF to demo sources and freeze a new baseline | Removes the demonstrated mismatch with two byte additions; ordinary source convention | Changes input hashes; requires separate experiment provenance |
| Automatically repair diffs or normalize source in the Harness | Could hide EOF mistakes | Alters the strict edit boundary and original input; unnecessary here |

## Decision
- Append exactly one LF byte to each of the two main demo source files, with
  no other content change. Keep tests, Harness and the English request unchanged.
- Record final LF for non-empty demo Python source as a convention in AGENTS.md.
  It is not automatic source normalization or permission to rewrite history.
- Create combinations-lf-2026-11-30 with independent baseline/workspace copies,
  the same 44 visible tests and byte-identical request. Only its two source hashes
  differ from the old prepared workspace. No combinations implementation is added.
- Preserve every previous experiment, baseline, log, capture and launcher. Link
  old/new source hashes in the new manifest. This decision supersedes only
  ADR 012's choice of future starting source bytes, not its feature/test contract.
- Reuse the exact experiment-only capture launcher bytes in the new directory,
  with a new configuration selecting DeepSeek V3.2 and twelve model calls. Keep
  private ignored logs, single-use capture and manual approvals unchanged.
- Future M7 runs must use fresh identical copies of this new pre-feature baseline,
  the same request, tools, visible tests and call ceiling for both model families.
  Define the hidden acceptance test separately before those runs. Do not reuse a
  feature-completed working copy or relabel earlier failed runs as the same input.

## Rationale
The small source convention removes the observed EOF obstacle without changing
the editor or asking the model to follow another format rule. A distinct frozen
baseline preserves reproducibility and honest comparisons. Instructor M2 version
checks and strict patch checks remain intact; M5 still requires an actual model
two-file edit and search trace, and M7 still requires identical starting inputs.

## Consequences
- This resolves acceptance of the two captured patches; it does not guarantee
  future patch correctness or complete the missing combinations feature.
- The main demo retains its 30 tests. The new experiment retains 44 tests and
  is expected to start with 31 passed and 13 missing-feature failures.
- Old experiments remain evidence on different source bytes. The new baseline
  is not a replay of unchanged historical input or a completed M7 comparison.
- Final-LF files can still be edited incorrectly. Existing EOF-aware recovery
  remains useful for other workspaces and future source changes.

## Verification
See the new experiment's evidence/verification.json, source-versions.json and
README.md for executed checks and hashes. Live run remains not started.
The main demo passed all 30 tests in Docker. The earlier temporary LF review's
complete 44-test report (31 passed / 13 expected failures) has source/test runner
fingerprints identical to the new workspace and is preserved with provenance.
Three current 44-test attempts timed out under the unchanged five-second limit;
they remain unverified with no invented counts. All cleanup succeeded. Input
integrity is verified; current execution timing is not. Both captured raw diffs
still applied on disposable LF copies with one manual approval each, and the
byte-identical copied capture launcher preserved their exact bytes privately.
