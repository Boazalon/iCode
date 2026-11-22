# Milestone 2: whole-file versus unified-diff experiment

Status: first live comparison completed with explicit student approval on
2026-11-22. Whole-file succeeded; diff was rejected as a corrupt patch.
Further live runs require separate approval.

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

This run provides live bad-patch rejection evidence. A successful diff preview
and the video recording remain pending. The student approved committing and
pushing the saved implementation and experiment evidence. Implementation and
recorded-run commit: `7a48644fddff1ef797a66b8e8fa6736d866a99eb`.

## Controlled inputs

- Read the original `demo_workspace/factorial.py` once; create two identical copies.
- Use the same explicit model, shared request, token budget, and behavior checks.
- Request: add `--help` while preserving existing factorial behavior.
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

Both versions receive these checks:

| Arguments | Expected behavior |
| --- | --- |
| `--help` | Usage on stdout containing `factorial.py` and `--verbose`; exit 0 |
| `5` | Only `120` on stdout; exit 0 |
| `5 --verbose` | Four multiplication steps, then `120`; exit 0 |
| `-3` | No result; `non-negative` error on stderr; exit 1 |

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

```sh
.venv/bin/python -B -m unittest discover -s tests -v
```

Unit tests mock OpenRouter, Docker, and user approval. Git applies patches only
to temporary fixtures. No generated Python is executed by these unit tests.
