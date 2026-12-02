# Documentation

Start with the [project overview](../README.md), then use the
[installation guide](installation.md) for complete setup and offline checks or
[architecture](architecture.md) for the implemented flow and safety boundaries.

## Repository map

| Location | Contents |
| --- | --- |
| [harness/](../harness/) | CLI, model client, native tools, editing, indexing, test isolation and tracing |
| [demo_workspace/](../demo_workspace/) | Model-produced factorial/combinations calculator and 44 visible tests |
| [tests/](../tests/) | Offline Harness tests using authored fixtures and mocked services |
| [experiments/](../experiments/) | Edit-format comparison and controlled two-model observer |
| [decisions/](decisions/) | 21 architecture decision records (ADRs) |
| [experiments evidence](experiments/) | Frozen requests, baselines, measurements, failures and demonstrations |
| [verification/](verification/) | Focused implementation checks and fresh-install evidence |
| [releases/](releases/) | Historical release closure and security review |

## Verification

The latest full clean-checkout verification tested commit
`6f2191151ac2011ed687db929194784e485fcff2` on macOS ARM64 / CPython 3.14.7:
**591 Harness tests and 44 isolated demo tests passed**, with real local CPU
indexing/search checked offline. Other platforms were not independently verified.

- [Fresh installation, 2026-12-02](verification/fresh-install-2026-12-02/README.md):
  environment, executed commands, filtered logs, model/cache checks and limits.
- [Model-error guidance verification](verification/m7-api-error-guidance-2026-12-01/README.md):
  591/44 results, safe CLI error cases and protected-file integrity.
- [Budget Guard verification](verification/budget-guard-2026-12-01/harness-tests.json):
  earlier 567-test result, before the later error-guidance correction.
- [Release closure](releases/m7-2026-12-01/README.md): historical release state.

Verification records identify the revision/files actually tested. Documentation
updates do not rewrite those hashes or retroactively verify a new revision.
Test counts are execution results, not a code-coverage percentage or proof that
every model-generated change will work. No CI is configured.

## Experiments and demonstrations

| Evidence | What it establishes |
| --- | --- |
| [Whole-file versus diff](experiments/milestone2/README.md) | Measured edit formats, retained failures and separately labeled successful replays |
| [Native tools and tracing](experiments/milestone3/README.md) | Live tool editing, call-limit stop and student-observed Respan trace |
| [Test-driven repair](experiments/milestone4/README.md) | Live DeepSeek repair: 20 passed/10 failed to 30 passed/0 failed, unchanged tests; failed attempts retained |
| [Successful multi-file change](experiments/milestone5/combinations-lf-2026-11-30/closure-2026-11-30/README.md) | Two source edits, 31/44 to 40/44 to 44/44; independent Docker replay |
| [Local embedding runtime](experiments/milestone6/local-embedding-smoke-2026-11-30/README.md) | Pinned CPU/offline runtime, dependency footprint and artifact provenance |
| [Index/cache verification](experiments/milestone6/semantic-index-2026-11-30/README.md) | Refresh, vector reuse, added/deleted files and current ranges |
| [Native semantic tool](experiments/milestone6/native-semantic-tool-2026-11-30/README.md) | Mocked search-to-read workflow and metadata-only semantic tracing |
| [Frozen grep/semantic comparison](experiments/milestone6/grep-semantic-2026-11-30/README.md) | Four predeclared questions: grep 3/4, semantic 2/4; timings and line-shift check |
| [Controlled two-model evaluation](experiments/milestone7/model-comparison-2026-12-01/README.md) | Both versions: 40/44 visible, failed held-out acceptance, 12/12 calls; timing/token/cost scopes |
| [Real Budget Guard demonstration](experiments/budget-guard/demo-2026-12-01/README.md) | One paid request exceeded the threshold; the next request was blocked before the call ceiling |

The successful multi-file run's textual search result was empty. Its closure
also preserves a separately identified failed coding run with nonempty filtered
search evidence. Do not combine their trace identities or imply a result from
one caused the success of the other. Ingestion acceptance alone does not prove
dashboard rendering; the records distinguish observations from unverified fields.

## Architecture decisions

| Topic | Records |
| --- | --- |
| Client and original file context | [001: response validation](decisions/001-openrouter-response-validation.md), [002: file context](decisions/002-single-request-file-context.md) |
| Diff editing and measurements | [003: patch engine](decisions/003-local-unified-diff-application.md), [004: CLI integration](decisions/004-cli-diff-integration.md), [005: edit comparison](decisions/005-edit-comparison-and-optional-metrics.md) |
| Native calls and observability | [006: bounded loop](decisions/006-native-tool-calls-and-bounded-loop.md), [007: Respan](decisions/007-minimal-respan-tracing.md) |
| Superseded demo proposal | [008: RoutePlanner](decisions/008-evolve-factorial-demo-into-routeplanner.md); the full proposed application was not implemented |
| Tests and code discovery | [009: isolated verification](decisions/009-isolated-unittest-verification.md), [010: discovery and search tracing](decisions/010-bounded-code-discovery-and-search-traces.md) |
| Multi-file development | [011: file creation](decisions/011-create-new-source-files-with-approval.md), [012: combinations baseline](decisions/012-combinations-task-and-reproducible-baseline.md) |
| Patch recovery and demo conventions | [013: rejected-patch feedback](decisions/013-source-aware-patch-recovery.md), [014: final LF](decisions/014-final-lf-demo-source-baseline.md), [015: timeout margin](decisions/015-test-suite-timeout-margin.md) |
| Semantic search | [016: CPU runtime](decisions/016-local-cpu-embedding-runtime.md), [017: index/refresh](decisions/017-semantic-index-and-refresh.md), [018: native tool](decisions/018-native-semantic-search-tool.md) |
| Evaluation, budget and errors | [019: controlled observer](decisions/019-controlled-model-comparison-observer.md), [020: reported-cost guard](decisions/020-reported-cost-budget-guard.md), [021: safe error guidance](decisions/021-safe-model-error-guidance.md) |

## Academic history and preservation

This is Exercise 1 of Advanced Systems Development Using AI, Assignment 2
(2026-2027), developed with AI coding assistance, reviewed changes and
reproducible verification. The instructor approved public hosting; the
repository is public and instructor access is retained. The local official
assignment and agent instructions are intentionally
excluded from Git; [the submission checklist](submission-exercise1.md) tracks
the instructor's video and packaging requirements. Final submission is separate
from completion of the seven implementation milestones.

| Milestone | Saved working commit | Evidence above |
| --- | --- | --- |
| M1: whole-file generation/update | `21dc46c` | Early source history and M2 comparison |
| M2: reviewed diff editing | `89da66f` (earlier implementation `7a48644`) | Edit-format comparison |
| M3: native tools and tracing | `2026aef` | Native tools closure |
| M4: isolated tests and repair | `fef6a5b` | Test-driven repair closure |
| M5: multi-file discovery/editing | `3d0ec86` | Successful combinations closure |
| M6: local semantic search | `f6bd238` | Runtime, index, tool and four-question records |
| M7: model comparison and personal feature | `1a86bbc`, followed by required error guidance in `6f21911` | Two failed trials, Budget Guard and focused correction |

Keep historical commits, raw local evidence, publication copies, failed results,
traces, baselines and manifests. Historical documents describe their dated
checkpoints; their older counts and pending statuses are not current claims.
Never overwrite closed experiment outputs or adjust recorded hashes to enable
a rerun. Inspect the recorded revision/settings before any separately authorized
reproduction, and use new output locations rather than existing evidence.

The [held-out acceptance test](experiments/milestone7/model-comparison-2026-12-01/held_out/test_acceptance.py)
was kept outside both model workspaces, prompts and indexes until both trials
finished. It remains outside those workspaces and the main demo and must stay
separate in future packaging. Do not select the repository root as the model's
workspace. The successful M5 demo does not replace the two failed M7 products.
