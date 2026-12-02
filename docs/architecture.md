# Architecture

iCode is a synchronous Python CLI coding harness for a selected, non-sensitive
Python workspace, developed with AI coding assistance for an academic course.
This page describes the implemented system; the
[ADRs](decisions/) preserve its design alternatives and historical checkpoints.

## Components and information flow

```mermaid
flowchart TD
    User["Developer"] --> CLI["CLI"]
    CLI -->|tools mode| Loop["Tool Loop"]
    CLI -->|whole-file or diff| Legacy["Legacy edit flow"]
    Loop <-->|messages and native tool calls| Client["OpenRouter client"]
    Legacy <--> Client
    Client <-->|direct HTTPS requests| OpenRouter["OpenRouter"]
    Loop -->|validated dispatch| Tools["Native Tools"]
    Tools <-->|reads and approved writes| Workspace["Selected Workspace"]
    Tools --> Semantic["Semantic Index"]
    Workspace -->|filtered Python source| Semantic
    Semantic --> Embeddings["Pinned local CPU embeddings"]
    Semantic <--> Cache["Workspace JSON index cache"]
    Loop -->|reported attempt costs| Budget["Budget Guard"]
    Budget -->|next-request decision| Loop
    Tools --> Runner["Docker Test Runner"]
    Workspace -->|snapshot| Runner
    Runner -->|create and inspect| Container["Disposable isolated container"]
    Container -->|report, output and exit status| Runner
    Runner -->|test feedback| Loop
    Loop -.->|filtered lifecycle events| Trace["Trace exporter"]
    Trace -->|separate key, single batch| Respan["Respan"]
```

The Docker boundary applies to generated-code execution. The CLI, file tools,
local embeddings and HTTP clients run on the host. The native tools have no
general shell-execution tool. OpenRouter receives the request and requested
source/tool feedback; local embeddings do not require a remote embedding API.
Respan receives a separate, filtered projection, not the conversation.

| Component | Responsibility | Implementation |
| --- | --- | --- |
| CLI | Select model/workspace/mode, receive request, show approvals and summaries | [cli.py](../harness/cli.py) |
| OpenRouter client | One HTTP attempt, response validation, native message decoding and usage capture | [llm_client.py](../harness/llm_client.py) |
| Tool Loop | Correlate call IDs, enforce call limits, return feedback and track verification | [tool_loop.py](../harness/tool_loop.py) |
| Native Tools | Validate exact arguments and dispatch the advertised operations | [tools.py](../harness/tools.py) |
| Workspace and editing | Constrain file access; validate and publish reviewed changes | [workspace.py](../harness/workspace.py), [patch_editor.py](../harness/patch_editor.py), [file_creator.py](../harness/file_creator.py) |
| Discovery and index | Filter bounded source scans; refresh local code vectors and current ranges | [discovery.py](../harness/discovery.py), [semantic.py](../harness/semantic.py) |
| Test execution | Protect tests, isolate execution, collect and validate structured reports | [test_integrity.py](../harness/test_integrity.py), [docker_test_runner.py](../harness/docker_test_runner.py), [test_runner.py](../harness/test_runner.py) |
| Budget Guard | Accumulate usable reported costs and decide whether another request is allowed | [budget.py](../harness/budget.py) |
| Observability | Export bounded, allowlisted metadata independently of editing | [tracing.py](../harness/tracing.py) |

## One tools-mode request

1. Capture the visible `tests/` manifest before the first model request. An unsafe
   or unavailable test tree stops the run without contacting the model.
2. Send the developer request and tool definitions directly to OpenRouter. No
   source filenames or repository contents are injected automatically.
3. Decode the assistant's native calls. Validate names and arguments, execute
   allowed operations, and return results with the original `tool_call_id`.
4. For an edit, require `read_file` to capture the exact source first. Validate
   the diff and reconstructed Python on a temporary copy, preview it, require
   explicit approval, recheck source bytes, then atomically replace that file.
   Creation uses a separate approved, exclusive no-overwrite operation.
5. After each successful patch or creation, automatically run the same full
   visible suite in Docker. Return structured test feedback to the model so it
   can propose another reviewed repair. Tests remain unchanged.
6. Before another HTTP attempt, enforce test integrity, the optional cost guard
   and the call ceiling. Export the trace at completion and report publication,
   verification and stop reason separately.

The eight native tools are `read_file`, `apply_diff`, `create_file`, `run_tests`,
`list_files`, `read_lines`, `search_text` and `search_semantic`. Search/range
results are navigation aids; they do not authorize a later edit without
`read_file`. Rejected patches can return bounded exact source/EOF context to the
model; see [ADR 013](decisions/013-source-aware-patch-recovery.md).

The default ceiling is five HTTP attempts, including failed requests. Preflight
failures count zero. The loop processes a valid final-call tool batch, including
approved edits and automatic tests, without sending another request. A natural
final answer retains `model_finished`. There are no automatic HTTP retries or
model substitutions. Known model/provider/tool-availability errors receive fixed
CLI guidance; unknown causes remain generic. See
[ADR 006](decisions/006-native-tool-calls-and-bounded-loop.md) and
[ADR 021](decisions/021-safe-model-error-guidance.md).

## Editing and verification boundaries

| Mode | File changes | Approval and verification |
| --- | --- | --- |
| `whole-file` (default) | Create or replace `factorial.py` from a whole-file reply | Historical direct-write behavior; no tools-mode approval/test lifecycle |
| `diff` | Edit existing `factorial.py` | Preview and explicit approval; no automatic tools-mode test loop |
| `tools` | Discover and edit permitted Python files; create new sources in existing directories | Explicit write approvals, protected tests and automatic isolated full-suite verification |

`FilePatch` checks headers, source freshness, `git apply --recount --check`,
application on a temporary copy and Python syntax before publication. Wrong
context and invalid Python leave the original unchanged. Native diff handling
may add one missing terminal LF to a recognized diff line; it does not repair
source content, missing headers or context. See
[ADRs 003](decisions/003-local-unified-diff-application.md),
[004](decisions/004-cli-diff-integration.md) and
[011](decisions/011-create-new-source-files-with-approval.md).

The Docker runner uses a preloaded image pinned by digest, `--pull=never`, no
network, a clean environment, non-root execution, read-only source/root,
resource/output limits and a 15-second suite timeout. It inspects isolation,
validates the report/exit status, checks source/test integrity and verifies
container/volume cleanup. It never falls back to host execution.

Missing/invalid reports, empty or skipped suites, timeouts, infrastructure
failures and cleanup failures cannot establish a pass. Approved edits remain
available for repair after failing tests. Verification is invalidated if the
workspace no longer matches the tested snapshot. See
[ADR 009](decisions/009-isolated-unittest-verification.md) and the later timeout
decision, [ADR 015](decisions/015-test-suite-timeout-margin.md).

## Local semantic indexing

The pinned `all-MiniLM-L6-v2` model produces 384-dimensional embeddings on CPU.
Optional ML imports and weights load lazily, from local Safetensors only, with
remote code disabled and no automatic download fallback.

The index parses Python's abstract syntax tree (AST) without executing it.
Functions and short statement blocks fit both 40 physical lines and 256 tokenizer
tokens. Oversized single lines are explicitly omitted. Each search rescans the
bounded workspace, reuses vectors for unchanged files and rebuilds edited files;
deleted/excluded files disappear. This is incremental reuse at file granularity.

`<workspace>/.icode-cache/index.json` stores validated hashes, ranges, versions
and vectors, without raw snippets. Results include current paths, names, line
ranges, hashes and cosine scores. Coverage flags expose skipped/truncated work.
Ranking is a bounded linear scan; a watcher or vector database is unnecessary
for this small demo. See [ADRs 016](decisions/016-local-cpu-embedding-runtime.md),
[017](decisions/017-semantic-index-and-refresh.md) and
[018](decisions/018-native-semantic-search-tool.md).

## Cost control and observability

Optional tools-mode `--max-cost-usd` uses exact `Decimal` costs decoded from the
same cached HTTP response. Each attempted request is accounted once, including
failed responses with usable usage. Missing cost is not zero. Incomplete costs
block continuation as `cost_unavailable`; reaching the threshold blocks it as
`budget_limit`. A valid received tool batch still runs, and a final answer keeps
`model_finished`. Specific API/integrity errors retain their own stop reasons.
**This is not a hard billing cap:** a completed call can exceed the threshold.
See [ADR 020](decisions/020-reported-cost-budget-guard.md).

Respan uses its own key and receives a workflow root with linked model/tool
spans. Prompts, diffs, raw read results and raw errors are excluded. The explicit
text-search exception exports only bounded filtered excerpts; semantic-search
spans contain coverage/counts, not queries or code. Export failure never repeats
model calls or tool actions. Ingestion acceptance is distinct from dashboard
verification. See [ADR 007](decisions/007-minimal-respan-tracing.md) and
[ADR 010](decisions/010-bounded-code-discovery-and-search-traces.md).

## Scope and limitations

This is an educational harness, not a production security boundary. Discovery
filtering/redaction is heuristic; use a non-sensitive workspace. Byte freshness
checks are optimistic, not filesystem locks, and multi-file edits are sequential,
not an all-or-nothing transaction. Index refresh assumes one CLI writer.
Embeddings/native-library work has no process-level timeout. Buffered traces can
be lost on abrupt termination. See the [installation guide](installation.md)
for verified platform scope and the [controlled evaluation](experiments/milestone7/model-comparison-2026-12-01/README.md)
for observed outcomes and measurement limits.
