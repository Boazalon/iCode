# Milestone 2: whole-file versus unified-diff experiment

Status (2026-11-22): original comparisons retain their failed diff results.
A later integration replay of a saved AI response succeeded using improved
`FilePatch` with `--recount`, Preview, explicit approval, and 4/4 Docker checks.
It made no new API call and is not a replacement comparison. Further live model
runs require separate approval.

## Evidence index and current result

| Experiment | Outcome and evidence |
| --- | --- |
| [First comparison](run-_ihg93of/report.json) | Baidu, `--help`: whole-file passed; diff corrupt at line 12. Original diff text was not saved. |
| [Updated comparison](run-gj7a7sap/report.json) | GPT-4.1 Mini, `negative-error`: whole-file passed; diff corrupt at line 16. Both response texts retained. |
| [AI repair attempt](repair-gpt41mini-42u6lxq3/experiment.json) | One separately approved model call; replacement diff also failed Git. |
| [Successful earlier demonstration](demo-gpt41mini-prompt2-dll9bxr0/experiment.json) | Separate model-generated diff, user-approved, 4/4 Docker checks passed. |
| [Local recount investigation](local-recount-0_szmt7_/results.json) | Exact failed comparison response applied temporarily with recount; 4/4 Docker checks passed. Wrong-context and unwanted-change controls included. |
| [Improved FilePatch integration](integration-filepatch-recount-jjdy9mbb/experiment.json) | Exact comparison response replayed through actual improved FilePatch; Preview, explicit approval, atomic replacement, 4/4 Docker checks. Zero new API calls. |

The updated comparison used identical baseline copies, the same model and shared
request, one call per format, and the same four checks. Its recorded measurements
remain unchanged:

| Mode | Edit | Checks | Output tokens | Total seconds | Reported USD cost |
| --- | --- | --- | --- | --- | --- |
| whole-file | applied | 4/4 | 224 | 4.219 | 0.0005184 |
| diff | failed | 3/4 on unchanged source | 128 | 2.781 | 0.0005216 |

Total seconds above include edit and Docker time, excluding human approval wait.
The later integration is local reuse, not evidence of a new successful two-format
API comparison. Its [original diff](integration-filepatch-recount-jjdy9mbb/model-response.original.diff),
[Preview](integration-filepatch-recount-jjdy9mbb/preview.txt), and
[full Docker outputs/exit codes](integration-filepatch-recount-jjdy9mbb/docker-tests.json)
are retained. The only edit changes the negative error to
`Argument must be non-negative (received -3)` for input `-3`; positive, verbose
and zero behavior remain intact. Historical model usage is referenced separately
from new usage (zero calls, zero output tokens and zero API cost).

Other retained failures: [Baidu HTTP 429](demo-llncmgrh/experiment.json),
[Flint truncation](demo-flint-pdt9wtuu/experiment.json),
[first Gemini logical rejection](demo-gemini-fi61vu0v/experiment.json),
[second Gemini logical rejection](demo-gemini-help-gs02weql/experiment.json),
[Gemini malformed/unrequested edit](demo-gemini-negative-zy8lpe4v/experiment.json),
and [earlier GPT malformed diff](demo-gpt41mini-error-ba1zgm4d/experiment.json).
Some saved `review.txt` files describe the historical pre-approval checkpoint;
use the finalized `experiment.json` and Docker records for the final outcome.
Hidden `.icode-diagnostics-*` directories contain intentional saved evidence,
not disposable temporary patch directories. Recording the video remains pending.

## First live comparison

Model: `baidu/ernie-5.5-flash-preview:free`, confirmed by both API responses.
Exactly two model calls were made, one per format, with zero retries or fallbacks.
The student confirmed checking the course balance both before and after execution.
Balance amounts were not collected or recorded.

| Mode | Edit | Docker checks | Output tokens | Edit seconds | Reported USD cost |
| --- | --- | --- | --- | --- | --- |
| whole-file | applied | 4/4 passed | 1382 | 7.164 | 0.0 |
| diff | failed | 3/4 passed | 1470 | 8.888 | 0.0 |

The requested `--help` behavior passed only for whole-file. Git rejected the diff
with `error: corrupt patch at line 12` before preview/approval. The unchanged diff
copy passed the three existing behaviors but failed `--help`; this is a failed
edit, not a partially successful implementation. The command exited with status 1
to reflect that result. No interactive patch approval was reached or supplied.

Docker checks took 1.304 seconds for whole-file and 0.912 seconds for diff,
separately from the edit times above. Reported output tokens totaled 2852 and
reported cost totaled USD 0.0. Diff used 88 more output tokens and about 1.724
seconds more edit time in this single run; it did not demonstrate a saving.
These measurements alone do not establish a general performance conclusion.

The rejected diff copy and original demo were verified byte-for-byte identical to
`baseline.txt`. Both Milestone 1 backups retained their pre-run Git blob hashes.
All eight Docker checks returned verified outcomes, and no `icode-comparison-`
containers remained after the run. Generated Python ran only in Docker.

Artifacts: [report](run-_ihg93of/report.json),
[baseline](run-_ihg93of/baseline.txt),
[whole-file result](run-_ihg93of/whole-file/factorial.py), and
[unchanged diff copy](run-_ihg93of/diff/factorial.py).
The existing experiment does not retain rejected raw model diffs; the report
preserves the rejection reason and measurements, not the failed patch text.

This run provides live bad-patch rejection evidence. At that time, a successful
diff preview was still pending; later demonstrations are indexed above. Video
recording remains pending. The student approved committing and
pushing the saved implementation and experiment evidence. Implementation and
recorded-run commit: `7a48644fddff1ef797a66b8e8fa6736d866a99eb`.

## Controlled inputs

- Read the original `demo_workspace/factorial.py` once; create two identical copies.
- Use the same explicit model, shared request, token budget, and behavior checks.
- Default scenario `help`: add `--help` while preserving factorial behavior.
- Optional `--scenario negative-error`: include the entered negative value in
  its existing CLI error, preserving all other behavior.
- One call per format, two total, zero retries and no fallback between modes.
- Require a preview and explicit approval for the diff; cancellation is recorded.
- Keep the original demo, backups, and earlier experiment directories unchanged.

Use a specific model ID. `openrouter/free` and other router IDs are rejected.
The report preserves returned model IDs; different IDs invalidate a fair model
comparison. Missing returned IDs are marked `unavailable`, not assumed equal.

## Before an approved live run

Check the course balance before and after the experiment as required by the
assignment. Verify the chosen model's current availability and price. Configure
the key through the existing environment mechanism; never print or paste it.

Docker Engine and the pinned official Python image must already be available.
The script checks image availability before model calls and never pulls an image
automatically. Git must also be installed. Source must be UTF-8 with LF line endings.

From the repository root, after approval and choosing an actual model ID:

```sh
.venv/bin/python -B -m experiments.compare_edits --model PROVIDER/MODEL --workspace demo_workspace
```

`PROVIDER/MODEL` is a placeholder, not a selected model. The command makes real
OpenRouter calls and executes the saved results only inside Docker.

## Behavior and isolation

In the default `help` scenario both versions receive these checks:

| Arguments | Expected behavior |
| --- | --- |
| `--help` | Usage on stdout containing `factorial.py` and `--verbose`; exit 0 |
| `5` | Only `120` on stdout; exit 0 |
| `5 --verbose` | Four multiplication steps, then `120`; exit 0 |
| `-3` | No result; `non-negative` error on stderr; exit 1 |

For `negative-error`, both versions instead receive `-3`, `5`, `5 --verbose`,
and `0`: the negative message must also include `-3`, zero prints `1` with exit 0,
and the positive/verbose checks retain the expectations above.

Each check uses a disposable container with no network, a clean environment,
UID/GID 65534, only the source file mounted read-only, a read-only root filesystem,
dropped capabilities, no new privileges, 128 MiB memory/no extra swap, half a CPU,
16 processes, and a five-second execution timeout. Containers are removed after
the check, including timeouts. Missing execution results are `unverified`.

## Results and measurement scope

A new `docs/experiments/milestone2/run-*` directory contains `baseline.txt`, both
`factorial.py` versions, and `report.json`. Partial rows are saved as the run
progresses. Output includes one row per format with edit status, test status,
output tokens, elapsed seconds, and USD cost.

Output tokens come from reported `usage.completion_tokens`; cost comes from
reported `usage.cost`. Zero cost is valid. Missing/invalid fields are `unavailable`.
Metrics survive rejected responses, including truncation. There are no separate
API calls for usage metadata. Headers and raw API responses are not stored.

Edit time includes generation, validation, and writing, excluding measured human
approval wait and Docker checks; both excluded durations are recorded separately.
There are no retries, so retry-inclusive time is the single-attempt edit time.
A failed or cancelled edit remains unsuccessful even if unchanged code passes
all behavior checks. Inspect `edit_status`, `test_result`, and `success` together.

For the video, show the request, a successful diff preview, both result rows, and
the behavior being checked. The first live run provides bad-patch rejection
evidence, but does not replace recording that demonstration for the video.

## Offline verification

### Diagnostics for future comparisons and demonstrations

New comparison runs save `model-response.redacted.txt` under each mode directory,
including available text from rejected/truncated responses. New report rows record
`model_response_file`, `failure_stage`, and redacted `git_stderr`. The original
model text is used unchanged for validation/application; the saved text is a
credential-redacted documentation copy and must not be substituted for the patch.
No Markdown removal, newline normalization, reply rewriting, or retry is performed.
The current `FilePatch` uses Git's `--recount` for both check and temporary
application: counts are inferred by Git without changing saved model text.
Context/source/target/syntax checks and explicit approval remain required.
Git acceptance does not prove the edit matches the request; logical review and
behavioral tests remain necessary.

For a separately approved demonstration through the existing CLI, add
`--diagnostics` to `--mode diff`. It saves the response and `diagnostics.json` in
a new `.icode-diagnostics-*` directory inside the chosen workspace. The JSON
includes the request/model, edit status, failure stage/Git error, and available
call/token/cost metrics. Preview/approval uses the existing `FilePatch` flow.
The flag is optional and does not grant approval for a live model call or patch.

These additions apply to future runs only. The first live comparison's report,
saved source files, and measurements remain unchanged; its missing reply cannot
be reconstructed. Later runs and the separate local replay are indexed above;
the latter does not represent an additional API call.

### Unit test command

```sh
.venv/bin/python -B -m unittest discover -s tests -v
```

Unit tests mock OpenRouter, Docker, and user approval. Git applies patches only
to temporary fixtures. No generated Python is executed by these unit tests.
Current final verification: 109 tests passed. See also
[recount regression evidence](recount-regression-2026-11-22.txt).
