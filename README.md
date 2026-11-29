# iCode

Educational Python coding harness for Assignment 2, Exercise 1. Current scope:
Milestones 1–4 have verified functionality. M4 includes demo tests, structured
results, isolated Docker execution, test protection, explicit run_tests and
automatic full-suite verification after approved tools-mode diffs. Iterative
repair is verified with mocked integration and a successful live DeepSeek V3.2
run: 20 passed/10 failed before repair, 30 passed/0 failed afterward with unchanged
tests. See the [M4 closure and retained failures](docs/experiments/milestone4/README.md).
iCode calls OpenRouter directly and
supports whole-file generation, approved single-file Unified Diff edits, a bounded
tool loop and minimal Respan tracing. The native-tools live edit, isolated behavior
checks, low-call-limit run and student-observed Respan trace are recorded in the
[Milestone 3 closure](docs/experiments/milestone3/README.md). Commit/push remain
pending explicit approval in that historical closure record. Saving the M4 version
in Git also awaits explicit approval; final video/submission work remains separate.

## Setup and use

Use Python 3.10 or later, Git, and a virtual environment with the packages in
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
The model can call `read_file`, `apply_diff` and the argument-free `run_tests`.
It must request `read_file` before `apply_diff`. Read results preserve
source text exactly and include `ends_with_newline`; tools instructions explain
the corresponding EOF marker. The workspace is chosen
by the user; the model cannot override it or bypass patch approval.

The CLI prints each tool request/result, while FilePatch retains Preview and
explicit `y`/`yes` approval. Results distinguish success, cancellation and error.
At completion, it prints the configured limit, actual HTTP attempt count, stop
reason and whether any patch was applied or cancelled. Applied and cancelled
can both be true when different attempts had different outcomes.

`--max-model-calls` is a positive integer, defaults to 5 and affects only tools
mode. Failed HTTP attempts count; failures before sending count zero. There are
no automatic retries. Tools-mode output is limited to 6000 tokens per model
request; whole-file and diff requests retain their 3000-token limit. The verified
route-count experiment used a 4-call full-run ceiling and a 1-call limit run.
The larger [RoutePlanner procedure](docs/experiments/milestone3/routeplanner-integration-plan.md)
remains a plan, not a delivered feature.
A last-call tool batch is processed and its results stay
in local history without an extra request. A final answer on the last permitted
call stops as `model_finished`, rather than `call_limit`. Other loop stop reasons
include `api_error`, `protocol_error` and `user_interrupted`; invalid workspace
setup is reported separately as `workspace_error` with zero calls.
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
the original tool-call ID. The CLI shows the command, five-second suite timeout,
counts, failing names/errors and passed/failed/unverified classification. Missing
reports have unavailable counts. Configured credentials are redacted from test
feedback. Only the test state, numeric counts/exit code and existing timing/link
metadata enter Respan, never output, names, reports or tracebacks. Every applied
tools-mode diff automatically runs that same suite and attaches its feedback to
the original apply_diff result. Cancelled/rejected edits do not trigger tests.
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

Only generated IDs, model/tool labels, round numbers, timestamps/durations,
controlled outcomes, final limit/count/stop reason and reported prompt/completion
token counts are exported. Missing token counts are omitted. Unsupported tool
names are labeled `unknown_tool`. Unsafe labels/IDs are replaced with omission
markers, and both configured keys are redacted recursively in exported values.
Prompts, file contents, diffs, arguments, raw tool results, conversation history,
paths, headers, environment dumps and exception text are excluded from the JSON
payload. Authentication headers are used only for their respective destinations.
Live model messages and patch bytes are not changed by export redaction.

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

Current verification: 371 harness tests passed. The recorded M3 verification
includes 14 experiment-wrapper tests and 21 Docker behavior checks/comparisons
(33 executions) and four smoke checks of the exact promoted main copy.
Tests mock OpenRouter, Respan and Docker;
real Git is used only on temporary fixtures. Live generated-code checks run in
disposable Docker containers with no network or secrets and bounded resources.
The existing factorial commands remain available; `route-count N` prints the
number of visiting orders using factorial(N). The full JSON RoutePlanner in
ADR 008 remains planned. Video preparation and saving the approved version in
Git still require their separate steps.
