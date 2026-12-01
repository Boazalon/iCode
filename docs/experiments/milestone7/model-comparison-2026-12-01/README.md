# Controlled model comparison: final evaluation

Prepared 2026-12-01 under the student's explicit approval of the Astra-reviewed
protocol. The student subsequently ran both models manually and authorized the
final offline evaluation. **Both delivered versions failed the requested task.**
No source was repaired and no additional inference was performed for evaluation.
Budget Guard, main-demo changes, commit and push remain outside this work.
The comparison is evaluated; M7 as a whole is not complete because its personal
feature and final presentation remain outstanding.
Design: [ADR 019](../../../decisions/019-controlled-model-comparison-observer.md).

## Final comparison

All values below come from the saved attempt journals, their reconciled final
results and four newly executed isolated Docker suites. The new visible runs
independently confirm the student's reported 40/44 result for each model.

| Model ID | Visible tests | Held-out acceptance | Calls | Run seconds | Input tokens | Output tokens | Reported USD | Changed source files |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `deepseek/deepseek-v3.2` | 40/44 passed; 4 failed | Failed, 0/1 | 12/12 | 481.942180 | 108067 | 1654 | 0.018929928 | 1: calculator.py |
| `openai/gpt-4.1-mini` | 40/44 passed; 4 failed | Failed, 0/1 | 12/12 | 132.584412 | 99066 | 5882 | 0.023578400 | 1: calculator.py |

Both runs stopped with `call_limit`, verification `failed`, with full **12/12
input/output/cost coverage**, twelve distinct generation IDs each and no recorded
measurement errors. All 24 client calls returned valid assistant messages;
tool patch rejection is distinct from an API failure. Combined reported cost:
**$0.042508328**. Provider and reported-model identities are also present for
every attempt; reported models match the selected IDs.

| Model | API seconds | Approval wait seconds | Run minus approval seconds (derived) | Actual providers |
| --- | ---: | ---: | ---: | --- |
| DeepSeek V3.2 | 182.492724 | 283.939658 | 198.002522 | DeepInfra 4 calls ($0.002027480); SiliconFlow 8 ($0.016902448) |
| GPT-4.1 mini | 82.824867 | 41.149187 | 91.435225 | OpenAI 12 calls ($0.023578400) |

Root run time includes manual review. The API and derived active times prevent
attributing all of the wall-time difference to model speed. GPT used less API
time here, emitted more output tokens and cost more, but neither implementation
is ready for this task. One trial per model, different providers and human
approval behavior do not establish a general model ranking.

### Executed final tests and preservation

- DeepSeek visible: **40 passed / 4 failed**, exit 1, 8.690416 seconds overall.
  With acceptance in a separate copy: **40 passed / 5 failed**, exit 1,
  6.357558 seconds. The specific held-out test failed.
- GPT visible: **40 passed / 4 failed**, exit 1, 5.055232 seconds overall.
  With acceptance in a separate copy: **40 passed / 5 failed**, exit 1,
  4.845945 seconds. The specific held-out test failed.
- Same pinned image, unchanged runner, 15-second suite limit, network-none,
  clean environment, non-root user, read-only inputs/root and resource limits.
  All four reports are complete and every container/report volume was cleaned.
- Both saved workspaces still match their original `final_files_sha256` records.
  All visible tests remain byte-identical to the frozen baseline. No file was
  added/deleted in either workspace; only calculator.py changed. factorial.py
  remained byte-identical to baseline in both versions. Both sources retain LF.
- The acceptance hash matches the pre-run definition. Only after both completed
  result files existed was it copied into temporary evaluation workspaces.
  Both expanded suites have the same test manifest digest, distinct from the
  original unchanged visible manifest. No hidden test was added to a delivered
  workspace. Evaluating a copy did not modify either original result.

Detailed evidence: [evaluation.json](evaluation.json),
[evaluation-console.txt](evaluation-console.txt), [comparison.json](comparison.json),
and `evaluation-integrity.json`. `delivered-deepseek.diff` and
`delivered-gpt41mini.diff` are derived comparisons of baseline versus delivered
source; they are **not** the model's original rejected diff proposals.

### Why both versions failed

Each delivered mathematical function passed all nine visible math tests. All
thirty legacy tests and the generic extra-argument usage test passed too, giving
40 passes. Four CLI combinations tests failed: ordinary selection, k > n,
negative selection and noninteger total. Both unchanged CLIs import only
factorial and have no combinations command branch.

The held-out command `combinations +52 +5` likewise exited **1** with the existing
usage message on stderr instead of delivering the required successful result.
This is missing command parsing/delegation, not a failed arithmetic assertion.
Neither run satisfies the explicit requirement to change both source components.

The student supplied findings from the original terminal outputs retained in a
separate ChatGPT conversation. [student-terminal-evidence.json](student-terminal-evidence.json)
records their provenance; no verified local sanitized terminal-log path was
provided. These findings report one applied calculator.py patch per model, an
explicit initial test run for DeepSeek and none before GPT's edit.
The latter is an instruction-following deviation: both copies still had the
same 31/13 offline preflight, request, tests, tools and call limit. Do not insert
a missing model-requested test retroactively or alter the comparison conditions.

| Model | Reported rejected diffs | Reported diagnostics and interpretation |
| --- | ---: | --- |
| DeepSeek | 2, both at git_check | `Patch context does not match at source line 1` and `source line 15`: the proposed old-side source context did not match. |
| GPT | 6: one headers, five git_check | First proposal lacked file headers and a hunk prefix at diff line 41. Later proposals lacked prefixes at line 43 (twice), line 15 (twice), then lines 12 and 15. These are structural unified-diff defects. |

The distinction is context correctness versus diff representation. A context
mismatch requires building the patch against the source actually read; missing
headers/prefixes mean the diff representation itself is incomplete. The Harness
rejected the proposals rather than silently supplying those missing parts.
Counts, stages and diagnostic messages here are **user-supplied terminal evidence**,
not independently reconstructed from the metrics. The observer retained no raw
patches or tool-event archive. Original rejected patch bytes remain unavailable,
so do not claim a byte-level root-cause replay or attribute old M5 EOF failures
to these M7 trials. All current source files retain their final LF.

Both exhausted the same twelve HTTP attempts before the CLI feature was delivered.
Patch proposals/recovery compete with discovery, reads and test-feedback turns
within that limit; tool calls themselves are not counted as model calls, and
multiple tool calls can occur in one response. The saved journal does not map
each rejected patch to a specific round, so six rejections must not be described
as six additional HTTP attempts. Final-call tool feedback can remain local under
the existing loop policy. More calls might allow more work, but this experiment
does not establish that either model would then succeed; no limit was increased.

### Search evidence and demonstration material

M7 trace IDs: DeepSeek `e82d7befbb424893bf62d55d072175ea`, GPT
`e2657563218344a198df658a930128dc`. Both local results record ingestion accepted.
The attempt journals do not contain search tools, queries, matches or delivery
flags. The user-supplied terminal findings report **successful list_files and one
successful search_text per run; search_semantic was not invoked in either run**.
Search result contents were not displayed in that terminal output. Consequently
nonempty hits, exact queries and the subsequent-request delivery flags cannot be
verified here. No local M7 span export was found, and no dashboard contents were
accessed (the attempted browser access was not approved). Ingestion acceptance
does not fill that content gap. No provider call or retrieval run was added to
obtain missing evidence.

Use preserved, clearly separated evidence for the video:

- **Successful two-source edit:** [M5 closure](../../milestone5/combinations-lf-2026-11-30/closure-2026-11-30/README.md),
  trace `21f810a2c4b5433b81e40af3a074e688`. Both calculator.py and factorial.py
  changed, progression 31/44 → 40/44 → 44/44, with independent Docker verification
  and unchanged tests. Its search result was confirmed empty; preserve that fact.
- **Actual nonempty textual search:** [earlier M5 evidence](../../milestone5/combinations-lf-2026-11-30/closure-2026-11-30/respan-nonempty-search-evidence.json),
  trace `bdcd1167edad495199d691e1b0271e82`, span
  `b57fd17530d24fab9423cb2f3125e4ce`. Five displayed matches, `truncated=true`,
  feedback supplied in a subsequent model request. This distinct coding run
  failed; do not merge its search excerpt into the successful run.
- **M6 search comparison and refresh:** [accepted M6 report](../../milestone6/grep-semantic-2026-11-30/README.md)
  and its `console.txt`, `definition.json` and `line-shift.json`: grep **3/4**,
  semantic **2/4**, saved lookup times and factorial range **5–17 → 7–19** after
  refresh. These real local-search measurements are independent of M7. The
  [native semantic integration](../../milestone6/native-semantic-tool-2026-11-30/README.md)
  provides mocked search → read_lines linkage, not evidence of a live M7 semantic
  tool call. No old lookup experiment was rerun or relabeled.

## Frozen inputs

The five-file clean pre-feature baseline is
`docs/experiments/milestone5/combinations-lf-2026-11-30/baseline`, not the successful
main demo or the historical edited experiment workspace. All original hashes
match its [M7 manifest](../../milestone5/combinations-lf-2026-11-30/closure-2026-11-30/m7-baseline-manifest.json).

Two independent copies were prepared in `workspaces/deepseek/` and
`workspaces/gpt41mini/`. At preparation their file bytes, inventories, source
fingerprints and visible test manifests were identical. They now retain their
different delivered calculator.py files. Files do not share inodes with the
frozen baseline. No workspace index existed initially; each trial started in a new Python process, using
the same pinned offline MiniLM weights. No model-specific warmup is performed.

| Input | SHA-256 |
| --- | --- |
| Complete baseline snapshot | `6540670c9df534b33b7b8e185ffdd4a477411abd310d6b4b33774939a0215e73` |
| Original M5 request bytes | `ffe1400296b15e32c266e0cb40a4b36d65604238c390e2eab235c1b5aebab408` |
| Request text after existing CLI strip | `130de8a447f22321d41f53f7fe22367cc89f3835e091f4014b9fac24ad5dafc4` |
| Visible TestBaseline digest | `612a82782a823c025fc7b364700dbd6a6d69122d355130c3f2b05a2cc6b71e13` |
| Held-out acceptance test | `b6158a3cd2a82664dc040395e6d4a6a8e2a3e68b961a6070ad69ead13318b71f` |

`experiment.json` records each baseline file's hash, the complete current Harness
source set (including M6), the observer, request, held-out test, dependency/model
manifests and exact local package/Python identities. Current HEAD is `f6bd238`.
The launch-time checks reject changed frozen inputs or a non-pristine selected
workspace. Historical M5 Harness hashes are not reused as M6 launch requirements.

## Preserved preparation verification

- **532/532 Harness tests passed**, zero failures/errors/skips, including 17 new
  observer/launcher tests. Real HTTP was blocked and dotenv disabled. Docker and
  model interactions in these tests were mocked. See `harness-tests.json`.
- Real isolated Docker preflight: **31 passed / 13 failed** in **each** independent
  workspace, exit 1 as expected for the not-yet-implemented feature. All 30 legacy
  tests passed in each report. Overall runner times: DeepSeek copy 8.453 seconds,
  GPT copy 4.814 seconds; these are preflight times, not model timings.
- Docker server **29.9.3** and the preloaded digest-pinned Python image verified.
  The existing runner enforces network-none, no secrets, non-root, read-only
  inputs/root, CPU/memory/process limits and a 15-second suite timeout. Both
  containers/report volumes were cleaned up. See `preflight.json`.
- All **10 pinned embedding artifacts** matched their existing manifest hashes,
  including Safetensors weights and tokenizer files. No weights were downloaded,
  no model was loaded, and no embedding inference was performed.
- The acceptance source was syntax-checked and its expected integer independently
  checked with standard-library `math.comb(52, 5)`. It was **not executed against
  either trial workspace**. Mocked evaluation tests verify separate evaluation
  copies and reporting of the acceptance test even when visible tests fail.
- Final byte-preservation, separation and source-convention checks are recorded
  in `integrity.json`. Existing evidence remains unchanged.

## Held-out evaluation

`held_out/test_acceptance.py` defines one new input, `combinations +52 +5`.
It requires stdout bytes `2598960\n`, empty stderr, exit 0 and the same two-second
CLI subprocess timeout used by visible CLI tests. The input is covered by the
original request but absent from visible combinations checks.

The test and its metadata are outside both model workspaces, prompts and indexes.
The launcher never sends them to either model. Only after **both** trials stop,
the evaluation command checks saved source/test hashes, runs visible tests, then
adds the held-out test to independent temporary evaluation copies. The unchanged
Docker runner captures a fresh expanded TestBaseline there. Delivered trial
workspaces remain unchanged, and the specific acceptance test outcome is read
from its ID even if another test fails. Inspect both source diffs separately to
confirm the reusable mathematical function and CLI delegation.

## Historical launch commands: both already executed by the student

The commands below document the original procedure. **Do not rerun either trial**;
its result directory is an exclusive started marker. The pre-inference checks
and key setup instructions below describe conditions before the manual runs.

Before approving inference, check the course portal balance and refresh public
model/provider availability, tool support and pricing. Metadata checks are not
proof that the particular course key can access a model. Keys must already be
configured in the process environment; this launcher does not read `.env`.

The approved manual order was DeepSeek first, then GPT, from the repository root:

```sh
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B -m experiments.m7_compare run --model deepseek/deepseek-v3.2
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B -m experiments.m7_compare run --model openai/gpt-4.1-mini
```

Each command invokes the existing iCode CLI in tools mode, automatically supplies
the unchanged frozen request, and enforces **12 actual HTTP attempts maximum**.
The client retains its 6000 requested output tokens and 30-second HTTP timeout.
All edit approvals remain manual. Use the same policy: review safe, in-scope
changes to the two existing sources without giving advice, rewriting patches or
requiring an already-correct implementation before approval. Reject unrelated or
unsafe changes consistently. Do not run the second model in the first workspace.

Routing, payload and model defaults remain unchanged. No local retry or silent
model substitution is added. An API/protocol error ends that trial with its
existing stop reason, even if fewer than twelve attempts were used. Preserve the
failure; explain unavailable/unsupported models and seek a new choice separately.
A tool-free final answer alone is not proof of unsupported tools. This compares
IDs through OpenRouter, not fixed providers or repeated statistical samples.

`results/<trial>/` is created exclusively at trial start. Filtered per-attempt
metadata is appended immediately; final results include call reconciliation,
known token/cost subtotals and coverage, timing scopes, trace status and delivered
file hashes. No prompts, conversation, raw replies, headers or raw errors are
serialized by the observer. The normal terminal still shows redacted previews.
Never delete a started result directory to disguise a retry.

Final evaluation was authorized and executed after BOTH result files existed
(command shown for provenance; the saved evaluation must not be overwritten):

```sh
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B -m experiments.m7_compare evaluate
```

The command prints one model row with visible/acceptance results, calls, elapsed
time, tokens, reported cost and stop reason; `evaluation.json` contains detailed
isolated reports and source-preservation checks. A passed test alone does not
establish compliance with the required two-source edit/delegation.

## Measurement limits and budget

The observer delegates exactly once to the original client and uses its existing
cost parser. Failed/truncated responses can still contribute usage. No HTTP
attempt means no charge row; missing cost is not zero. Totals are `unavailable`
when incomplete, with a separate known subtotal and reported-attempt count.
`Decimal(str(cost_usd))` sums captured values but cannot restore precision already
lost in the existing float parser. It does not enforce a dollar budget.

Root trace elapsed time includes tools, Docker and human approvals, ending before
Respan export. API durations and approval input waits are recorded separately.
Preparation and later evaluation are outside model-run time. Requested/reported
model, provider and generation identities are retained when available. Respan
export failure does not alter model execution or local measurement.

Public metadata was checked **2026-11-30**, not queried during this offline work:
DeepSeek tool-capable endpoints listed $0.259–$0.54 input and $0.38–$0.96 output
per million tokens; GPT-4.1 mini listed $0.40/$1.60.
Sources: [DeepSeek endpoints](https://openrouter.ai/api/v1/models/deepseek/deepseek-v3.2/endpoints),
[GPT endpoints](https://openrouter.ai/api/v1/models/openai/gpt-4.1-mini/endpoints).

Using the high listed rates, no cache discount and 72k requested output tokens
per model: 100k cumulative input tokens **per model** gives **$0.27832 for the
pair**; 300k gives **$0.46632**. Input totals are scenarios, not enforced limits.
Recommend a **$1 reserve** and check balance again after the experiment. Neither
this estimate nor the future Budget Guard guarantees a hard billing ceiling.
