# iCode

Educational Python coding harness for Assignment 2, Exercise 1. Engineering
work through all seven milestones is closed with the student's approval.
The published release had **567 Harness tests** and **44 isolated demo tests**;
see the unchanged [release record](docs/releases/m7-2026-12-01/README.md).
The focused M7 error-guidance correction is documented in
[ADR 021](docs/decisions/021-safe-model-error-guidance.md), with current offline
verification of **591 Harness tests** and **44 isolated demo tests** in
[its verification record](docs/verification/m7-api-error-guidance-2026-12-01/README.md).
The accepted M6 comparison remains grep **3/4** versus semantic **2/4**.
M7's [two-model comparison is evaluated](docs/experiments/milestone7/model-comparison-2026-12-01/README.md):
both delivered versions passed 40/44 visible tests and failed the held-out CLI
acceptance test after 12/12 calls. Each changed only calculator.py; the missing
CLI delegation is preserved as a failed feature. The selected personal feature,
Budget Guard, is implemented and demonstrated on a real task: one DeepSeek call,
**$0.000589356** reported against **$0.0001**, then **budget_limit** before the
three-call ceiling. No source edit was made. The student performed the live run;
release closure made no inference request. Final video and submission remain
separate; see the [video/submission checklist](docs/submission-exercise1.md).

Earlier milestone history: M4 includes demo tests, structured
results, isolated Docker execution, test protection, explicit run_tests and
automatic full-suite verification after approved tools-mode diffs. Iterative
repair is verified with mocked integration and a successful live DeepSeek V3.2
run: 20 passed/10 failed before repair, 30 passed/0 failed afterward with unchanged
tests. See the [M4 closure and retained failures](docs/experiments/milestone4/README.md).
iCode calls OpenRouter directly and
supports whole-file generation, approved single-file Unified Diff edits, a bounded
tool loop and minimal Respan tracing. The native-tools live edit, isolated behavior
checks, low-call-limit run and student-observed Respan trace are recorded in the
[Milestone 3 closure](docs/experiments/milestone3/README.md). M4 is saved in
`fef6a5b`; its historical closure records the corresponding push verification.
The first M5 components add bounded code discovery, filtered search traces and
approved create-only Python source files. The student completed an exploratory
three-run source split through iCode; the exact two-file result passed all 30
unchanged tests in Docker and was promoted to the main demo. The filename-free
combinations task then succeeded through iCode: two approved source patches
improved the unchanged 44-test suite from 31 to 40 to 44 passing. The exact result
and its tests are promoted to the main demo. Independent Docker replay and the
promoted copy passed all 44 tests; all 465 Harness tests passed. The
[M5 closure](docs/experiments/milestone5/combinations-lf-2026-11-30/closure-2026-11-30/README.md)
preserves the clean pre-feature baseline for M7, earlier failures and trace status.
M5 is saved in `3d0ec86`. The separate M7 comparison now preserves both failures;
use the successful M5 result for the two-source-edit demonstration. Final video
remains outstanding.
The combinatorial calculator replaces the unimplemented RoutePlanner plan.
Final video/submission work remains separate.

<a id="m7-planning-budget-guard-not-implemented"></a>

## M7 personal feature: Budget Guard

Budget Guard replaces Run Report as the selected personal feature. Implementation
was authorized only after the controlled comparison was closed. The comparison
artifacts, both failed delivered versions, request, baseline, observer and
acceptance test remain unchanged. Design and focused Astra review decisions:
[ADR 020](docs/decisions/020-reported-cost-budget-guard.md).

Tools mode accepts optional **`--max-cost-usd`**, a positive finite Decimal.
Zero, negative values, NaN and infinity are rejected before input/HTTP. The flag
is rejected in whole-file/diff modes, rather than silently leaving them unguarded.
It is off by default. Example for a separately authorized real run:

```sh
.venv/bin/python -B -m harness.cli --mode tools --model PROVIDER/MODEL --workspace demo_workspace --max-model-calls 5 --max-cost-usd 0.05
```

This command is a usage example, not an offline test command. It can contact
OpenRouter and requires a configured key and separate inference authorization.

### Cost flow and stop behavior

The existing client still decodes assistant messages normally and preserves the
legacy float `ModelMetrics.cost_usd`. Only when guarded, it additionally decodes
the same cached response with `parse_float=Decimal`, storing `exact_cost_usd`
before API/protocol validation. This is a second local parse, not another HTTP
request or an independent billing lookup. Provider extension fields remain
ordinary JSON values when sent back to the model.

`harness/budget.py` accumulates usable exact costs once per HTTP attempt, using
the existing finally-accounting pattern without importing experiment code.
Failed responses with usage count too. Reported zero is known; missing, boolean,
string, negative and nonfinite costs are unavailable. A failure before HTTP counts
zero attempts. No retry, source normalization or editor change is introduced.

After completing a valid received tool batch, the guard blocks another request:

| Condition | Stop reason |
| --- | --- |
| A cost is missing/invalid or cannot be summed exactly with bounded resources | `cost_unavailable` |
| Complete accumulated cost is at least the budget | `budget_limit` |
| Cost permits continuation but the HTTP-attempt ceiling is reached | `call_limit` |

Existing API/protocol errors, interruption and test-integrity failures keep their
own reasons. A valid final answer retains `model_finished`, even with a last-call
overrun or unavailable cost, because no further request is needed. Costs and
coverage are still displayed. Approved edits and automatic full-suite tests from
an already received batch are preserved. Guard reasons take priority over
call_limit when both would block continuation.

The CLI prints budget, known cost subtotal, accounted/attempted coverage and any
overrun. Partial sums are explicitly incomplete; an unknown overrun is not shown
as zero. A known subtotal or individual cost may prove an overrun even when its
exact amount remains unavailable. Respan model/root metadata projects only exact
cost strings, coverage and controlled status fields, never raw replies or keys.
Trace failures cannot cause another model request or change budget accounting.

Local Decimal precision is selected for exact arithmetic rather than relying on
the default 28 digits. Representation/arithmetic is bounded to 4096 digits to
avoid untrusted exponents consuming unbounded resources. This is not a dollar
ceiling; an unusable representation blocks continuation as cost_unavailable.
Without the flag, response decoding, payloads, output and tracing retain their
prior behavior. New result cost fields are None when disabled, preserving JSON
serialization of unguarded results.

**Budget Guard is not a hard billing cap.** A call's final cost may become known
only after it finishes, so that call can exceed the remaining budget. It does not
reserve credits, predict missing charges or fetch them afterward.

Offline verification results are in
[docs/verification/budget-guard-2026-12-01](docs/verification/budget-guard-2026-12-01/harness-tests.json).
The [real demonstration](docs/experiments/budget-guard/demo-2026-12-01/README.md)
preserves its filtered terminal output and actual cost/coverage/stop result.
Respan ingestion was accepted in that output; independent dashboard inspection
of the new cost fields remains unverified. Do not rerun the one-use launcher.

## Setup and use

For a fresh environment, see the [installation guide](docs/installation.md),
including pinned local model preparation that preserves experiment evidence.
Base-only use needs Python 3.10 or later, Git, and a virtual environment with the packages in
`requirements.txt`. Configure `OPENROUTER_API_KEY` in the environment or a local
ignored `.env` file; never commit credentials. See `.env.example`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B -m harness.cli --model PROVIDER/MODEL --workspace demo_workspace --mode diff --diagnostics
```

The CLI command makes a real API call; use it only with an approved model/budget.
`whole-file` is the default mode and supports creating or replacing `factorial.py`.
`diff` requires an existing `factorial.py`; a missing file stops before an API call.
Keep experiments on separate copies to preserve the main demo.

## Native tools mode (Milestone 3)

With `OPENROUTER_MODEL` set to your chosen tool-capable model ID, run:

```sh
.venv/bin/python -B -m harness.cli --mode tools --model "$OPENROUTER_MODEL" --workspace demo_workspace --max-model-calls 3
```

This command contacts OpenRouter when a non-empty request is entered at `You >`.
It is a usage example, not an offline test command. Enter a small change request
for the existing `factorial.py`, such as including the negative input value in
its error message. No file content is automatically placed in the initial prompt.
The model can call `read_file`, `apply_diff`, `run_tests`, `list_files`,
`read_lines`, `search_text`, `search_semantic` and `create_file`.
It must request `read_file` before `apply_diff`. Read results preserve
source text exactly and include `ends_with_newline`; tools instructions explain
the corresponding EOF marker. The workspace is chosen
by the user; the model cannot override it or bypass patch approval.

The CLI prints each tool request/result, while FilePatch retains Preview and
explicit `y`/`yes` approval. Results distinguish success, cancellation and error.
At completion, it prints the configured limit, actual HTTP attempt count, stop
reason and whether any patch was applied or cancelled. Applied and cancelled
can both be true when different attempts had different outcomes. File creation
and creation cancellation are reported separately from patch results.

`--max-model-calls` is a positive integer, defaults to 5 and affects only tools
mode. Failed HTTP attempts count; failures before sending count zero. There are
no automatic retries. Tools-mode output is limited to 6000 tokens per model
request; whole-file and diff requests retain their 3000-token limit. The verified
route-count experiment used a 4-call full-run ceiling and a 1-call limit run.
The historical [RoutePlanner procedure](docs/experiments/milestone3/routeplanner-integration-plan.md)
was not implemented and is superseded by the future combinatorial calculator.
A last-call tool batch is processed and its results stay
in local history without an extra request. A final answer on the last permitted
call stops as `model_finished`, rather than `call_limit`. Other loop stop reasons
include `api_error`, `protocol_error` and `user_interrupted`; invalid workspace
setup is reported separately as `workspace_error` with zero calls.
On `api_error`, tools mode explains an explicitly reported unavailable model,
missing tools endpoint or unavailable provider, then asks the user to choose
another tool-capable model with `--model PROVIDER/MODEL`. Recognition uses bounded
known error-message forms, never HTTP status alone. Unknown/malformed errors get
a fixed generic explanation without exposing provider text, headers or keys.
The user chooses whether to rerun; there is no automatic fallback or retry.
Valid final answers without tool calls remain `model_finished`. See
[ADR 021](docs/decisions/021-safe-model-error-guidance.md) for scope and limitations.
Tools mode captures a fixed `tests` manifest before its first model request.
An unavailable/unsafe test tree stops as `test_baseline_error` with zero model
calls; detected changes stop as `test_integrity_error`. Test files remain readable
but cannot be patched in tools mode. Older edit modes retain their behavior.

Tools mode shows controlled progress and summaries instead of raw conversation,
file-read results, provider errors or final model prose. Patch Preview uses the
existing credential redactor; it is still a code review display, so use only a
non-sensitive demo workspace. An applied edit alone does not verify behavior.
Patch failures retain `patch_failed` and report their stage and a safe reason to
both the model and terminal. Recognized Git diagnostics retain error categories
and line numbers; paths, source context, arbitrary exception text and environment
details are omitted. A bounded diagnostic can explain several missing headers
and line prefixes at once. Tools alone may append one terminal LF to a recognized
diff line, with a console notice; the same processed diff is checked, previewed
and applied. No headers, prefixes, EOF markers or source content are repaired.
The harness creates no permanent diff/error archive. The experiment-only wrapper
captures original arguments separately; it does not send them to Respan.
`run_tests` invokes the fixed full unittest suite through the isolated Docker
runner, returning a separate structured report, stdout/stderr and exit code with
the original tool-call ID. The CLI shows the command, fifteen-second suite timeout,
counts, failing names/errors and passed/failed/unverified classification. Missing
reports have unavailable counts. Configured credentials are redacted from test
feedback. Only the test state, numeric counts/exit code and existing timing/link
metadata enter Respan, never output, names, reports or tracebacks. Every applied
tools-mode diff or successful creation automatically runs that same suite and
attaches its feedback to the original tool result. Cancelled/rejected writes do
not trigger tests.
Failures retain approved edits for a later model repair with another source read
and manual approval. Last-budget edits still run tests without another model call.
The final summary separates publication, current-code verification and stop reason.
Verification applies only while the selected workspace fingerprint still matches
the tested copy; external changes invalidate it. There is no extra repair loop,
automatic rollback or redundant end-of-loop test run. The live repair used the
ordinary CLI, retained a cancelled incorrect proposal, then applied a separately
approved correct patch and finished passed in 6/6 calls. Legacy whole-file/diff
modes retain their historical behavior.
It exports minimal Respan traces
when a separate Respan key is configured, as described below.
`--diagnostics` remains limited to `whole-file` and `diff`; combining it with
`tools` is explicitly rejected. The older modes retain their prior behavior.

## Recovery after a rejected native diff

A rejected `apply_diff` with a captured source returns a bounded `recovery`
object in addition to the existing error code, stage and safe message. It states
`applied=false`, identifies the checked source as `sha256:...`, and reports
`source_state` and `requires_read_file`. A still-matching source includes exact
EOF facts (`ends_with_lf`, `ends_with_crlf`, LF line count and byte length).
For a recognized Git context failure, `source_context` contains nearby complete
snapshot lines, their range, EOF inclusion and Git's reported hunk location.
The location anchors the excerpt; it is not an exact mismatching-character
diagnosis. The instruction tells the model to rebuild context from actual source,
not from a previously rejected proposal.

Context is limited to 11 lines and 4 KiB serialized JSON, and recovery to 8 KiB.
Spaces, tabs, CR/LF bytes and an unterminated last line are preserved exactly.
An oversized or recognizable credential-bearing excerpt is omitted with a
controlled reason; it is never clipped/redacted and called exact. Changed or
unverifiable sources invalidate the cached editor and require a new `read_file`;
they return no old source/EOF excerpt as current. Freshness is a check-time
observation, not a filesystem lock. Tests remain read-only.

Recovery goes only to the model through the ordinary tool result. Console and
Respan projections retain their previous allowlists and do not export this
source/version data. read_file output, Unified Diff input, strict Git validation,
recount, manual approval, automatic tests and model-call limits are unchanged.
See [ADR 013](docs/decisions/013-source-aware-patch-recovery.md).

An optional private capture launcher is prepared for **one next combinations
experiment only**, with the unchanged source/tests/request and twelve-call
ceiling. It records exact raw diff and snapshot bytes outside model access under
ignored logs/, never in Respan. The launcher is not a permanent harness feature
and has not been executed. See the
[prepared recovery experiment](docs/experiments/milestone5/combinations-2026-11-29-85wxjhl_/recovery-next-README.md).

## Code discovery (first M5 component)

Discovery starts from the request alone, without injecting filenames or repo
contents. The model obtains paths through its tools:

| Tool | Arguments | Result |
| --- | --- | --- |
| `list_files` | `{}` | Sorted relative text/source paths, including subdirectories |
| `read_lines` | `{"path":"src/math.py","start_line":2,"end_line":8}` | One-based inclusive line numbers and filtered text |
| `search_text` | `{"query":"factorial"}` | Case-sensitive literal matches with relative path, line number and filtered matching line |
| `search_semantic` | `{"query":"where are intermediate multiplication steps printed?"}` | Up to three distinct blocks with relative path, name, inclusive range, cosine score and refresh coverage |

Each matching line appears once. An empty result is a successful lookup, distinct
from invalid arguments or a read error. Inspect `truncated` before treating a
result as complete; `skipped_files` counts unreadable/unsupported files or tree
branches in listings/searches. Range reads beyond EOF return available lines.
Filtered/clipped discovery results do not create edit snapshots: the model still
needs `read_file` before `apply_diff`.

All three tools use the same exclusions, including direct range reads. They admit
`.py`, `.md`, `.rst`, `.txt`, `.json`, `.toml`, `.yaml`, `.yml`, `.ini` and `.cfg`;
exclude hidden paths, secret/credential/personal-data names, Git, dependencies,
build/output/cache/log directories and recognized generated/lock filenames;
and refuse symlinks, hardlinks and special files. Text reads require UTF-8 without
NUL bytes. Known credential patterns/configured keys, sensitive assignments and
absolute paths/URLs are filtered before clipping. These are conservative rules,
not a universal detector for secrets or arbitrary generated files; use a
non-sensitive demo workspace. Legacy exact `read_file` behavior is unchanged.

Limits per invocation: 4096 visited entries, depth 16, 256 KiB per file,
2 MiB of text scanned, 200 listed files, 200 requested lines, 50 matching lines,
500 characters per returned line and 12 KiB of serialized result. Query length
is at most 200 characters and relative paths at most 240 characters. Incomplete
scans/results and clipped lines set `truncated`; oversized/unsupported files are
skipped in searches and return controlled errors for direct reads. No discovery
tool executes code, modifies files or makes an HTTP request.

## Local semantic search

`harness.semantic.SemanticIndex` provides `refresh()` and
`search(query, limit=3)` as a local Python API. The native
`search_semantic({"query":"..."})` tool delegates to this engine using the default
top three. It accepts query only; the workspace and search limits cannot be
overridden by the model. Construction does not import the ML libraries or load
weights; semantic computation loads the pinned local MiniLM model on CPU with
offline-only settings. Install the optional dependencies from
`requirements-semantic.txt` and prepare the pinned local snapshot using the
[fresh installation guide](docs/installation.md). The earlier
[runtime verification](docs/experiments/milestone6/local-embedding-smoke-2026-11-30/README.md)
is historical evidence, not an installation script to rerun.

AST-based functions/short blocks fit both 40 lines and 256 tokenizer tokens,
including special tokens. Single lines that cannot fit are omitted explicitly.
Only filtered Python source is embedded. Discovery also excludes experiment,
evidence and baseline directories. Every search refreshes a workspace-specific
`.icode-cache/index.json`: unchanged files reuse their vectors, while edits,
additions and deletions update the current line ranges. JSON contains hashes,
model/chunking versions and vectors, without raw snippets. Results contain
distinct relative paths/ranges, current AST block names, hashes and cosine scores. Check refresh
`truncated`, `skipped_files` and `skipped_blocks` before assuming full coverage.

See [ADR 017](docs/decisions/017-semantic-index-and-refresh.md) and
[index verification](docs/experiments/milestone6/semantic-index-2026-11-30/README.md).
Use a returned path/start_line/end_line with `read_lines` to inspect the code.
Names use qualified functions/methods (for example `Calculator.multiply`) or
generic module-statement labels; split blocks include their range. Names are
regenerated from the current AST even when cached vectors are reused. All
discovery/indexing line numbers count physical Python lines, including CRLF;
Unicode separators inside string literals do not move subsequent line numbers.
Neither search nor read_lines captures an edit snapshot.

An empty index returns success, `code=index_empty`, empty matches and an
explanation. Missing local model/dependencies, cache failures and search failures
return controlled errors and fixed messages, with no automatic download. The
model may fall back to list_files/search_text. Semantic search spans contain
only counts/coverage, controlled codes, IDs, timing and feedback-delivery status.
Their query, names, paths, code and vectors are never exported to Respan.
See [ADR 018](docs/decisions/018-native-semantic-search-tool.md) and
[mocked native verification](docs/experiments/milestone6/native-semantic-tool-2026-11-30/README.md).
The [frozen four-question comparison](docs/experiments/milestone6/grep-semantic-2026-11-30/README.md)
recorded **grep 3/4** and **semantic search 2/4** on the same 76 filtered blocks.
Both fixed queries and premarked answers were preserved. The report includes
lookup/setup/refresh timings and a successful experiment-only line shift from
`calculator.py:5–17` to `7–19`. The main demo and M7 baseline were unchanged.

## Create a new source file (M5 component)

`create_file({"path":"combinatorics.py","content":"def combinations(n, k):\n    ...\n"})`
proposes an entirely new `.py` source in the selected workspace. It does not
require a prior read. The tool validates syntax without executing code, shows
a credential-redacted Preview and asks `Create this file? [y/N]`. Only `y`/`yes`
approves. The supplied UTF-8 bytes are preserved, including whitespace and EOF;
empty modules are permitted. Content is limited to 256 KiB, and unsupported
control characters are rejected. No new dependency or configuration is required.

Only permitted relative paths in existing directories are accepted. Discovery
exclusions and the reserved, case-insensitive top-level `tests` tree apply.
Hidden paths, traversal and symlink parents are rejected. Parent directories
are not created automatically. An exclusive OS create refuses every existing
target, including files, directories and dangling links, even if the target
appears during approval. New files are owner-readable/writable only (0600).
Failed writes attempt cleanup of their own partial file; a cleanup failure is
reported as `creation_cleanup_failed` and requires inspection. A hard process
kill can leave an incomplete new file. A failed retry never overwrites it.

After approval, the existing test manifest is rechecked before creation. A
successful creation invalidates earlier verification and automatically runs the
same isolated full suite, even on the final model call. Its report/output/exit
status are returned under the original create_file call ID. Failure or unverified
tests retain the approved file for a later `read_file` + `apply_diff` repair.
Creation does not supply an edit snapshot. FilePatch/apply_diff remain unchanged.

Respan records creation outcome, model/tool linkage and controlled test metrics
with `test_trigger=after_create_file`; no source, Preview, target path, arguments
or raw feedback is exported. See
[ADR 011](docs/decisions/011-create-new-source-files-with-approval.md) for the review,
trade-offs and the reproducible network-blocked verification command.

## Respan tracing (tools mode only)

Use a separate free Respan account as required by the assignment. Create its own
API key and configure `RESPAN_API_KEY` in the process environment or your ignored
local `.env`. `.env.example` contains empty settings only. Keep the OpenRouter
key in `OPENROUTER_API_KEY`; never paste either key into requests, code, videos,
traces or Git. No Respan gateway/provider-key configuration is used: model calls
still go directly to OpenRouter with only the OpenRouter credential.

Run the same tools-mode command above. Each valid loop run collects a workflow
root, model-attempt spans and tool spans, then exports them in one HTTP request
to `https://api.respan.ai/api/request-logs/bulk/`, authenticated only with the
Respan key. Each span shares the run's trace ID; `metadata.model_span_id` links
a tool to the model span that requested it, and `metadata.tool_call_id` records
the original call ID when safe to export. All operations are children of the
workflow root, so their real start/end times remain accurate. Durations include
time waiting for patch approval.

Lifecycle fields include generated IDs, model/tool labels, round numbers, timestamps/durations,
controlled outcomes, final limit/count/stop reason and reported prompt/completion
token counts are exported. Missing token counts are omitted. Unsupported tool
names are labeled `unknown_tool`. Unsafe labels/IDs are replaced with omission
markers, and both configured keys are redacted recursively in exported values.
Prompts, file-read contents, diffs, arguments, raw tool results, conversation history,
headers, environment dumps and exception text are excluded from the JSON payload.
Authentication headers are used only for their respective destinations.
Live model messages and patch bytes are not changed by export redaction.

The approved [ADR 010](docs/decisions/010-bounded-code-discovery-and-search-traces.md)
exception automatically adds `metadata.search_result` to successful `search_text`
spans: only permitted relative paths, line numbers, filtered excerpts and
controlled truncation/skipped counts. A second allowlist/filter at the exporter
limits each search to five excerpts of 200 characters, 2 KiB serialized evidence
per span and 8 KiB of search evidence per run. Further evidence is clipped or
omitted explicitly. Search queries and other discovery results are never exported.
The existing tool-call/model-span IDs link this evidence to the lookup.
`feedback_in_model_request` becomes true only after a subsequent model HTTP
attempt includes the result in its history; false covers final-budget results.
This records supplied context, not proof of model comprehension or task success.
Offline tests verify the filtered export. The successful filename-free combinations
run called search_text before its two approved source edits and received trace
ingestion acknowledgement 21f810a2c4b5433b81e40af3a074e688. The student then confirmed
both dashboard and Raw tab: matches=[], truncated=false, skipped_files=0,
outcome=success, feedback_in_model_request=true and reported status_code=200.
The observed search result on that successful trace is empty. A student-provided
Raw excerpt and screenshot now also confirm five displayed nonempty matches on
earlier failed trace bdcd1167edad495199d691e1b0271e82, with truncated=true and
feedback_in_model_request=true. The M5 closure records the minimal sanitized
evidence and keeps the two run identities/outcomes separate for the final video.

With no Respan key, the loop continues and prints `Tracing warning: missing_key`.
Timeout, network/HTTP failure, invalid acknowledgement and partial rejection are
also reported separately from editing. There are no export retries or repeated
model/tool actions. Export uses a five-second requests timeout and disables
redirects. At most 500 spans fit the documented single-batch API; an oversized
trace is not uploaded and reports `too_many_spans`. A recording failure reports
`recording_error`. Abrupt process termination can lose in-memory trace data.

An accepted acknowledgement prints the trace ID with `dashboard verification
pending`. It confirms ingestion acceptance, not successful dashboard rendering.
The student confirmed the successful trace in the dashboard: three model calls
and two tools in order, displayed status 200. See the closure evidence for the
trace ID and attribution; this is distinct from the CLI acknowledgement alone. Respan may compute its own
cost estimates from the supplied model/token information; iCode does not claim
those are provider-reported charges. Legacy modes do not export traces.

Official format references: [Create a span](https://www.respan.ai/docs/apis/spans/create-span),
[Create spans in bulk](https://www.respan.ai/docs/apis/spans/create-spans-in-bulk).

## Milestone 2 edit flow

Capture source bytes → send that source and the request to the model → pass the
unchanged reply to `FilePatch` → validate target and source version →
`git apply --recount --check` → apply with `--recount` to a temporary copy →
validate Python syntax → show Preview → require explicit `y`/`yes` approval →
recheck source bytes → atomically replace the target.

Git recount computes hunk line counts from the diff body. iCode does not rewrite
the reply, repair code, retry model calls, or switch modes automatically. Wrong
context, unsafe targets, changed source and invalid Python still stop the edit.
Git and syntax checks do not establish logical correctness; inspect Preview and
test behavior separately. The patch engine never executes generated code.
Optional diagnostics save redacted response text and failure-stage/Git details;
display/documentation redaction does not alter the patch used for application.

## Evidence and verification

- [Experiment index](docs/experiments/milestone2/README.md): comparisons, failures,
  saved responses, usage and isolated Docker results.
- [Original GPT comparison](docs/experiments/milestone2/run-gj7a7sap/report.json):
  whole-file succeeded; diff failed with `corrupt patch at line 16`.
- [Later integration](docs/experiments/milestone2/integration-filepatch-recount-jjdy9mbb/experiment.json):
  replayed that exact response through improved `FilePatch`, with Preview and user
  approval; all four Docker checks passed. Zero new model calls. This does not
  replace or change the original comparison result.
- [ADR 004](docs/decisions/004-cli-diff-integration.md) and
  [ADR 005](docs/decisions/005-edit-comparison-and-optional-metrics.md) explain
  the design, diagnostics, prompt, comparison scenarios and limitations.

```sh
.venv/bin/python -B -m unittest discover -s tests -v
```

Current verification: all 465 Harness tests passed with dotenv loading disabled
and actual HTTP blocked. The two create_file expectations were explicitly
authorized to follow the fifteen-second default; no demo assertions were changed.
See ADR 015. The 27 discovery/trace tests cover filtering, traversal,
links/special files, invalid inputs, output/scan budgets, native feedback, approved
editing with automatic verification and trace failure isolation. Another 33
creation tests cover exclusive/no-overwrite behavior, approval races, protected
tests, syntax/encoding/size, failed-write cleanup, automatic verification/repair,
call limits, CLI summaries and content-free creation traces. Another 34 recovery
and private-capture tests cover historical rejected patches, exact bounded
feedback, stale-source invalidation, next-request delivery and unchanged safety
boundaries. The recorded M3 verification
includes 14 experiment-wrapper tests and 21 Docker behavior checks/comparisons
(33 executions) and four smoke checks of the exact promoted main copy.
Tests mock OpenRouter, Respan and Docker;
real Git is used only on temporary fixtures. Live generated-code checks run in
disposable Docker containers with no network or secrets and bounded resources.
The existing factorial commands remain available; `route-count N` prints the
number of visiting orders using factorial(N). The main demo now separates the
reusable calculation from CLI handling, preserving the public factorial import
and Python -I compatibility. The main demo now includes the model-produced
combinations command and its 44 unchanged visible tests. Running
`python -I -B demo_workspace/factorial.py combinations 5 2` prints 10. The clean
pre-feature baseline remains in the separate LF experiment for future M7 runs.
M5 evidence, remaining search-evidence/video work and the proposed commit are documented
in the closure; no M6 work has started.
