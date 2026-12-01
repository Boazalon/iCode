# Budget Guard: one short real-task demonstration

Prepared 2026-12-01. **The student completed and approved the real demonstration.**
The saved sanitized terminal output was independently read during release
closure; its results and hash are in [result.json](result.json). Preparation
records below remain historical evidence, not authorization to repeat the run.
The assistant made no inference call, implementation change or test rerun for
this demonstration or closure.

## Observed result

| Field | Recorded value |
| --- | --- |
| Model | deepseek/deepseek-v3.2 |
| Budget | $0.0001 |
| Reported cost | $0.000589356 |
| Overrun | $0.000489356 |
| Model calls / ceiling | 1 / 3 |
| Cost coverage | 1 / 1 |
| Stop reason | budget_limit |
| First tool | read_file: success |
| Further model request | None sent |
| Patch / file creation | No / no |
| Verification | unverified (not_run), expected after a read-only action |
| Trace | bb5d8572c6244ffeb15608788dbb0a4c |

The observed positive charge exceeded the threshold on the first call, and the
second call was prevented with two model attempts still available. This shows
next-request control and also why the threshold is not a hard billing cap.
The --help change was intentionally not delivered: the guard stopped before
the edit phase. Both the isolated copy and main demo retain their starting hashes.

Respan ingestion was accepted according to the saved CLI output. Dashboard/Raw
inspection of the new cost metadata has not been independently performed. Use
the saved filtered terminal output for the video and label that distinction.

## Task and expected sequence

The frozen `request.txt` asks for a useful `--help` option: brief usage for
factorial, route-count and combinations, stdout only, successful exit, preserving
existing behavior/tests. The first assistant response is requested to contain
exactly one read_file for factorial.py, then wait for its result before proposing
an edit. This is an actual CLI improvement and the normal source-capture/edit
sequence requires another model turn.

Use **deepseek/deepseek-v3.2**, the existing default routing, **$0.0001** reported
cost budget and **3 HTTP attempts** maximum. The unchanged main demo was copied
byte-for-byte into `workspace/`, including its 44-test suite. No source solution
or new visible test was added. The main demo and closed comparison are untouched.

The goal is to show the guard protecting the next turn after a real source read,
before editing. It is not to claim the --help task was completed. Expected, not
guaranteed: one model attempt, read_file succeeds, cost coverage 1/1 and
budget_limit while 1 < 3. No edit should be needed for this demonstration.

## Budget basis

The closed M7 DeepSeek journal reported **$0.00060778** for its first request;
the smallest reported call cost was **$0.00035082**. The selected **$0.0001**
threshold is below every observed call and about six times lower than that first
call. These are historical observations, not a quote for this new request.

Public DeepSeek metadata was read on 2026-12-01 without inference; tools-capable
endpoints remain listed, including SiliconFlow and Featherless with recent 100%
five-minute availability. Pricing remained within the previously observed ranges.
Source: https://openrouter.ai/api/v1/models/deepseek/deepseek-v3.2/endpoints

The threshold is **not a hard billing cap**. The first call can cost more before
the guard learns its final charge. Missing cost may instead yield cost_unavailable;
reported zero permits continuation up to the same small call ceiling. Model/tool
behavior and provider caching can vary. Preserve the actual result; never invent
budget_limit or automatically retry to obtain it.

## Historical manual command: already executed, do not repeat

```sh
cd /path/to/icode &&
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B docs/experiments/budget-guard/demo-2026-12-01/launch.py
```

`launch.py` is a fixed one-use demonstration launcher, not new Harness behavior.
It verifies the copy/request hashes, loads only the two required credentials into
the environment from existing environment values or `.env` (without interpolation
or shell evaluation), then calls the unchanged CLI with the approved flags. It
does not print keys or store a raw terminal log. The ordinary credential redactor
filters stdout/stderr before both terminal display and evidence storage.

The request is supplied automatically; do not paste it again. Other input retains
manual approval. `terminal.redacted.txt` is created exclusively with mode 0600
and is also the one-use start marker. The launcher refuses to overwrite it, so
no failed or completed attempt is silently retried. Credentials already present
in the process environment take priority. Respan uses the existing separate key
and filtered Budget Guard metadata; no remote dashboard access is performed here.

## Video evidence to retain

Keep the sanitized terminal output and its trace ID. Show the selected model,
call limit 3, budget $0.0001, actual reported cost, any overrun, cost coverage,
calls made and stop reason. A successful guard demonstration has budget_limit
with fewer than 3 model calls. Explain why the second model request was prevented
even though the user requested a real CLI change. The normal next-request rule
preserves a valid received tool batch; it does not roll back an approved edit.

Closure verified final source/test hashes against `manifest.json` and recorded
the observed outcome separately, preserving the manifest and preparation
integrity file unchanged. The prior 44/44 isolated demo result has the same source
fingerprint as this copy; it was not rerun during demonstration closure.
