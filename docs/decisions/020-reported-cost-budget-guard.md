# 020: Guard the next model request using exact reported costs

## Date
2026-12-01

## Status
Accepted under the student's explicit Budget Guard implementation authorization,
following the focused Astra review. The student then performed and approved a
real one-call demonstration and authorized release on 2026-12-01. This ADR is
included in the release with subject `feat: add model comparison and budget guard`.
No additional inference is authorized for release closure.

## Context
The two-model comparison is closed and its source, measurements and evidence
must remain byte-identical. The Harness currently bounds HTTP attempts but not
reported spending. ModelMetrics.cost_usd is a per-attempt float used by legacy
diagnostics and the frozen experiment observer. Converting that float later
cannot recover the original JSON numeric precision. Model calls may report a
cost even when API/protocol validation fails; missing cost is not zero.

## Considered Options
| Option | Advantages | Disadvantages |
| --- | --- | --- |
| Sum the existing floats | Smallest change | Loses original precision and can make incorrect threshold decisions |
| Decode every response number as Decimal and convert assistant fields back | One parse | Changes provider-extension types and introduces recursive normalization/serialization risks |
| Keep normal parsing and additionally decode exact usage only when guarded | Preserves existing messages, metrics and disabled behavior | Small additional local JSON parse of the same cached response bytes |

## Decision
Use the third option. Add optional tools-mode --max-cost-usd, accepting only a
positive finite Decimal. Reject its use in legacy edit modes before input/HTTP
rather than silently ignoring it. No new dependency or edit-policy change.

Retain ModelMetrics.cost_usd and its normal float behavior. A guarded loop opts
into an exact_cost_usd field decoded using parse_float=Decimal from the same
response, without another HTTP attempt. Accept finite nonnegative numeric costs
(integers or Decimals); reject booleans, strings, missing/nonfinite/negative data.
Capture before API/protocol validation. Reset per-attempt data before HTTP.

A small Harness-owned BudgetGuard reuses the observer's finally-accounting
pattern without importing experiment code. Record only if metrics.calls advanced,
once per attempt ID, including failed responses. Keep a known subtotal and
accounted/attempted coverage. Never substitute zero for unavailable cost.

Use local Decimal contexts sized for exact addition, with Inexact trapped and
the platform's exponent range. Bound arithmetic representation to 4096 digits,
not the dollar amount. An unrepresentable aggregate is cost_unavailable, with
the earlier known subtotal retained. Adding zero preserves the other operand
without rounding. Use str(Decimal), not fixed-point expansion, in CLI/JSON.

### Stop precedence and already received work

1. Test integrity/baseline failures keep existing priority. Existing API/protocol
   errors and interruption retain their original stop reason and all captured
   cost information. They already prevent another request.
2. A valid final answer keeps model_finished, even if the last reported cost is
   missing or exceeds the budget. Show incomplete cost/overrun separately.
3. Execute an already received valid tool batch, preserving manual approval and
   automatic isolated tests. Do not discard paid-for results or approved edits.
4. If another turn would be needed: unavailable/inexactly aggregatable cost
   yields cost_unavailable; otherwise subtotal >= budget yields budget_limit;
   otherwise retain call_limit when the HTTP-attempt ceiling is exhausted.
   Cost reasons take priority when both limits would prevent the next turn.

Thus budget_limit/cost_unavailable identify why the next request is blocked,
not a replacement for a more specific existing failure or natural completion.
The bound on HTTP attempts, no-retry policy, tools and editor remain unchanged.

### Observability and compatibility

When active, display the budget, known accumulated cost, coverage and any overrun;
mark incomplete totals explicitly. An incomplete sum has unknown overrun status
unless the known subtotal or a single usable reported cost already proves an
overrun; its exact overrun amount remains unavailable. Disabled result cost
fields are None, preserving ordinary JSON serialization of unguarded results.
If an exact overrun representation itself
exceeds bounded resources, show that the overrun is positive but its exact amount
is unavailable. Allowlist Decimal cost strings, booleans and numeric coverage
in Respan model/root metadata; never export requests, replies, arguments or keys.
Telemetry failures cannot change accounting or trigger another model call.

Without the flag, use the existing decode path, payload, result presentation and
tracing behavior. The closed comparison code and all experiment evidence remain
unchanged. Its launch-time historical hashes are intentionally not regenerated
to permit rerunning the closed trials against this newer Harness.

## Rationale
This applies the approved feature at the next-request boundary while protecting
the already established edit/test lifecycle and legacy JSON consumers. Exact
reported values and explicit partial coverage make budget decisions explainable.

## Consequences
Budget Guard is **not a hard billing cap**: a call's final cost may only become
known after it completes, so that call can exceed the remaining budget. It does
not reserve provider credit, estimate missing usage or fetch billing afterward.
Missing cost stops continuation only when active; one final call can still have
unknown cost. Extreme numeric representations fail closed rather than consuming
unbounded arithmetic resources. The separately authorized real-task demonstration
now provides observed next-request blocking evidence, as recorded below.

## Review and verification

Astra performed the focused design review and read-only implementation review.
The review confirmed the next-request boundary, failed-attempt accounting,
single counting in finally, unchanged assistant-message types and filtered trace
metadata. Resolved findings cover disabled-mode JSON serialization/unknown cost
fields, unknown versus proven partial overrun, exact arithmetic at the 4096-digit
boundary, and a positive subtotal followed by a cost equal to the budget.

Executed on 2026-12-01:
- **567/567 Harness tests passed**, including **35 Budget Guard tests**, zero
  failures/errors/skips. dotenv was disabled and actual requests HTTP blocked.
  Provider, Respan and Docker interactions in that suite were mocked. Cases
  include exact/over threshold, zero/missing/invalid cost, failed responses,
  interruption, preflight zero attempts, duplicate IDs, multi-tool batches,
  automatic post-edit verification, both limits, natural completion, provider
  JSON round-trip compatibility, exact original numeric lexemes, bounded extreme
  exponents and trace export failure/privacy.
- **44/44 unchanged main demo tests passed in real isolated Docker**, exit 0,
  cleanup confirmed. The fixed runner/image and isolation were unchanged.
- CLI help was inspected with dotenv disabled and no model call.
- Closed experiment/demo/editor byte-preservation checks are recorded separately.

Machine-readable evidence is under `docs/verification/budget-guard-2026-12-01/`:
`harness-tests.json`, `demo-docker.json`, `review.json` and `integrity.json`.
The preceding 566-test pass before the last review edge-case fix is preserved as
`harness-tests-before-final-review-fix.json`; the final result is 567 tests.
No closed M7 trial, acceptance evaluation, retrieval experiment or live inference
was rerun during offline verification.

## Accepted real demonstration and release

The student manually ran the separate --help task on an unchanged demo copy.
The preserved filtered log records DeepSeek, budget $0.0001, cost $0.000589356,
overrun $0.000489356, coverage 1/1, one of three allowed calls, successful
read_file and budget_limit. No second model request, source edit or file creation
occurred. unverified/not_run is expected because this was a source read, not an
edit. The task itself was not completed; the guard feature was demonstrated.
Trace bb5d8572c6244ffeb15608788dbb0a4c was accepted according to terminal evidence;
dashboard cost-field inspection is not independently verified.

The source hashes still match the executed 567/44 verification, so release closure
did not repeat those tests. The student authorized focused staging, the release
commit and a normal push. The final chat records the commit ID and remote-ref
comparison; resolve the release reference using
`git log -1 --format=%H --grep='^feat: add model comparison and budget guard$'`.
