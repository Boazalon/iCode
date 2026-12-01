# 019: Observe a fixed two-model comparison outside the Harness

## Date
2026-12-01

## Status
Accepted by the student after the focused Astra review. Preparation, a dedicated
observer, mocked verification and isolated baseline preflight are authorized.
Those preparation permissions did not include live calls or publication. The
student subsequently completed both manual trials, accepted their evaluation,
and authorized the release commit and normal push on 2026-12-01. This ADR is
included in the release with subject `feat: add model comparison and budget guard`.

## Context
Exercise 1 requires two model families on the same M5 multi-file request and
clean revision, with a held-out input authored before either run. Existing
ModelMetrics retains per-attempt measurements, including some failed responses,
but the loop exposes no run cost/token total. Historical M5 timing/cost gaps
cannot be reconstructed. The current M6 Harness must remain the same for both
trials; the historical M5 manifest's Harness hashes are provenance only.

## Considered Options
| Option | Benefit | Cost |
| --- | --- | --- |
| Manual accounting from terminal/traces | No new code | Cost is absent from traces; failed-attempt data can be lost |
| Add general reporting to the Harness | Reusable product feature | Changes the system under comparison and exceeds this preparation |
| Dedicated experiment observer around the current CLI/client | Reuses request validation, metrics, loop, approval and Docker isolation | Small temporary observation hooks and focused tests required |

## Decision
Use experiments/m7_compare.py for this one frozen comparison. Prepare two
independent copies of combinations-lf-2026-11-30/baseline and its original request.
Freeze current Harness sources, observer, settings and local runtime identities.
Select deepseek/deepseek-v3.2 and openai/gpt-4.1-mini, twelve HTTP attempts each,
6000 requested output tokens per attempt, unchanged routing and no local retries.

Temporarily observe ask_model_with_tools and subclass ModelMetrics.record while
calling the original implementations exactly once. Persist filtered per-attempt
metadata in finally, including failure usage, then reconcile calls and trace
tokens. Never serialize prompts, source, messages, response_text, headers or raw
provider errors. Restore all hooks. Unknown measurements stay unknown; publish
known subtotals and coverage. Decimal(str(cost_usd)) sums already captured float
values, without claiming original JSON precision. It is not a Budget Guard.

Use the original CLI, substituting only its initial input with the frozen request;
all edit approvals remain manual. Measure root trace time (including tools and
approval, excluding Respan export), API time and approval waits separately.
Store requested/reported model, provider and generation IDs when available.
No provider pinning or fallback to another model; failures remain trial results.

Freeze one acceptance test for combinations +52 +5: exact stdout 2598960 plus LF,
empty stderr and exit zero. Keep its file/hash outside both model workspaces,
prompts and indexes. Do not run it on either delivered version until both trials
stop. Then use separate evaluation copies and the unchanged Docker runner with
an extended TestBaseline; retain the original delivered sources byte-for-byte.

## Rationale
The observer fills a measurement gap without changing production behavior or
adding dependencies. Independent copies, empty local indexes, separate processes,
the same tools/tests/timeouts and consistent manual review reduce avoidable
differences. Preserving routing measures the selected IDs through OpenRouter,
not a provider-controlled or statistically replicated model comparison.

## Consequences
- Two single trials are descriptive evidence, not a general model ranking.
- Reported cost may be incomplete and retains the existing float precision.
- The launcher refuses changed inputs or reuse of a started trial; failures are
  never overwritten or silently retried. A retry needs a separately named trial.
- Local package/model and Docker readiness are checked before paid calls; course
  balance and current metadata must be checked again before authorized inference.
- Budget scenarios are approximately $0.28/$0.47 for 100k/300k aggregate input
  tokens per model and 72k output tokens per model at conservative listed rates.
  Recommend a $1 reserve for the pair; no hard billing cap is enforced.
- Preparation verification and remaining limits are recorded with the experiment.
  No M7 completion is claimed before live comparison and later personal feature.

## Authorized final evaluation

On 2026-12-01 the student reported completing both manual trials and explicitly
authorized final offline evaluation, preserving both failures. Four isolated
Docker runs confirmed 40/44 visible tests for each version and failure of the
predefined acceptance test in separate evaluation copies. Both delivered versions
and the held-out test retained their saved hashes; only calculator.py changed in
each trial. comparison.json and evaluation.json record measurements and outcomes.
The original source, observer and experiment settings were not changed.

Local M7 metrics contain no raw rejected patches or search spans. The student
subsequently supplied original terminal findings: DeepSeek had two source-context
mismatches; GPT had six structural diff defects; both used search_text once and
neither invoked search_semantic. These details retain student-report provenance;
search result contents/delivery flags and original rejected patch bytes remain
unavailable. The attempted read-only browser inspection was not approved and no
dashboard content was accessed. Existing successful M5 two-source and M6 search
evidence are linked separately. No new inference, Budget Guard, commit or push
was performed for evaluation. Publication was authorized separately afterward.
Resolve the release commit with
`git log -1 --format=%H --grep='^feat: add model comparison and budget guard$'`.
