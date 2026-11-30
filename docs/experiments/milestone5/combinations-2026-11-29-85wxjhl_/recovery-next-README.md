# Next combinations experiment: source-aware rejection recovery and private capture

Prepared 2026-11-29. No model/API call has been made. This is a new recovery
trial of the existing task, not a rewrite of earlier preparation or failed runs.
The two source files, three visible test files and request.txt remain identical
to the frozen pre-feature baseline. This preparation implements no combinations
source and changes no demo test or request.

## Scope of the approved change
Native apply_diff failures now receive structured, bounded recovery data:
explicit no-change status, the checked snapshot's SHA-256 version, precise EOF
facts and, for recognized context mismatches, exact complete nearby source lines.
Changed/unverifiable sources lose their cached edit snapshot and require
read_file before another edit; no stale excerpt is returned as current.
The ordinary Git validator, diff format, manual approvals, test protection,
automatic verification and call counter remain unchanged.

The system guidance tells the model to distinguish a rejected proposal from
actual file contents and rebuild context from recovery or a fresh read. This is
not evidence yet that real model success improves. A future live run is needed.
Old whole-file/diff modes do not acquire this tools-only recovery behavior.

## One-use local capture
`capture_recovery_next.py` is an experiment-only launcher, not a harness flag.
It temporarily wraps the native method in this process and delegates each call
once with unchanged arguments/results. The method is restored on exit, including
interruption. Capture is restricted to this workspace and the existing two
source paths; other workspaces/paths are not captured.

Under the existing private ignored logs/ tree, each unique mode-700 capture
session contains mode-700 attempt directories and mode-600 files:
- raw.diff: exact decoded model diff, encoded UTF-8 before terminal-LF processing.
- processed.diff: representation derived with the unchanged native LF normalizer;
  this is labeled derived, not an independent OS-stdin recording.
- source.snapshot: exact original bytes captured by read_file when available.
- git-stderr.txt: local raw Git diagnostic when available.
- metadata.json: attempt sequence, relative target, hashes, byte lengths, outcome,
  error code and editor stage. Interrupted attempts are explicitly labeled.

No requests, headers, credentials, full conversation or new Respan fields are
captured/exported. Raw capture is intentionally unredacted to preserve evidence;
it remains private and Git-ignored, with any future publication copy redacted
separately. The prepared educational source contains no secrets. Capture does
not inspect .env or follow model-selected output paths.

Bounds: 32 attempts, 128 KiB per diff representation, 256 KiB per snapshot and
8 MiB total session files. Over-limit/failed captures warn and let the ordinary
action continue; data is never truncated and called exact. An interrupted or
partially failed capture can be incomplete, so inspect its metadata/files before
claiming replay evidence. Capture errors never repeat an editor action.

The launcher creates logs/recovery-next.started exclusively and refuses reuse
after the trial starts, including an aborted trial. It validates frozen inputs
and the approved current harness against next-recovery-run.json. The older
check_ready.py intentionally describes the old harness and is not changed or
used here. No previous log, metadata or used workspace is reset.

## Prepared launch, from the repository root
Use the same GPT-4.1 mini family and twelve-call ceiling as the immediately
preceding failed run, to keep model/task/inputs fixed while evaluating recovery.
Pricing/availability and private credentials were not queried. The existing
OpenRouter and separate Respan credentials must already be configured privately.
The command below has not been executed.

```sh
(
  set -e
  ICODE_M5_RUN="$PWD/docs/experiments/milestone5/combinations-2026-11-29-85wxjhl_"
  ICODE_M5_LOG="$(mktemp "$ICODE_M5_RUN/logs/gpt41mini-recovery-XXXXXX")"
  chmod 600 "$ICODE_M5_LOG"
  printf 'Log: %s\nRequest to paste at You >:\n' "$ICODE_M5_LOG"
  cat "$ICODE_M5_RUN/request.txt"
  umask 022
  /usr/bin/script -q "$ICODE_M5_LOG" /bin/sh -c '
    stty -icanon min 1 time 0
    exec "$@"
  ' sh "$PWD/.venv/bin/python" -B "$ICODE_M5_RUN/capture_recovery_next.py"
)
```

At You >, paste the unchanged printed request. Review every proposed diff. The
launcher runs the ordinary CLI with --mode tools, --model openai/gpt-4.1-mini,
the same workspace and --max-model-calls 12. It adds no request text, fixes or
automatic approval. Check course balance before/after the actual run.

Preserve success/failure, raw log and capture session. After a context rejection,
inspect the next attempted request's recovery path without assuming a final
tool result reached another model call. Capture makes local deterministic replay
possible; it does not make a failed patch valid. No M7 hidden acceptance test
or controlled two-family comparison is introduced here.

## Offline checks
The full 465-test harness suite passed with dotenv disabled, actual HTTP blocked
and model/Respan/Docker mocked. Real Git acted only on temporary fixtures.
Historical M3 Qwen context failures and the rejected-proposal state confusion
case are replayed without repair; a subsequent actual successful Qwen capture
still applies byte-exactly with manual approval. The actual M2 count-only patch
still succeeds through recount. A saved M5 manual control with removed EOF
markers gets precise EOF/context feedback while remaining rejected.

Other tests cover whitespace/Unicode/CRLF excerpt preservation, unchanged LF
metadata semantics, whole-line/JSON bounds, sensitive excerpt omission, stale
and unavailable sources, a source change during recovery, next-request feedback,
last-call behavior, protected tests, no extra Respan/observer content, and private
capture bounds, restoration, interrupted approval, capture-write failures and
single-use launch. Automatic test execution and APIs are mocked in these checks;
no generated code is run on the host and no new Docker/live verification is claimed.

Reproduce without allowing actual HTTP or dotenv reads:

```sh
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B - <<'PY'
import unittest
from unittest.mock import patch
with patch('dotenv.load_dotenv'), patch('requests.sessions.Session.send', side_effect=AssertionError('Network disabled')):
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.discover('tests'))
raise SystemExit(not result.wasSuccessful())
PY
```
