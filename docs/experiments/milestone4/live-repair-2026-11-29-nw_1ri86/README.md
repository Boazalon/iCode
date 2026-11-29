# Prepared live unchanged-test repair demonstration

Date: 2026-11-29. Status: PREPARED; no model run has been performed by Codex.

## Prepared inputs and offline verification
- `workspace/` is the only workspace to pass to iCode. It contains the demo with
  one seeded bug and byte-identical copies of the existing tests.
- `baseline/` preserves the correct original demo and the same tests, outside the
  model's permitted workspace. `evidence/seed.diff` shows the only seeded change:
  factorial's upper loop bound. The separate verbose loop and source EOF remain
  unchanged. This is an authored test mutation, not model output.
- The existing isolated Docker runner returned failed, 20 passed/10 failed, exit
  1 and a complete 30-test report. Cleanup succeeded. See the saved preflight
  report/stdout/stderr; no OpenRouter/Respan request was made.
- `experiment.json` fixes the selected model `qwen/qwen3-coder-next`, call ceiling
  6, initial hashes and preflight result. `evidence/protected-before.json` records
  104 protected inputs, including all 88 original M3 evidence files and every
  harness module. Main demo and tests were not changed.

## Before the live command
Check the course balance before and after the actual experiment. Docker must be
running with the already available pinned Python image. The normal CLI uses the
existing process environment/ignored .env configuration for OPENROUTER_API_KEY
and the separate RESPAN_API_KEY. Do not display credentials or paste them into the
terminal request. Current model availability/prices were not queried during this
offline preparation.

## Launch the ordinary CLI, from the repository root
This precheck refuses a workspace whose initial source/tests changed; it does
not reset or overwrite experiment evidence. No API request occurs in the
precheck. The final `script` command below starts the regular CLI directly, with
an interactive terminal for the request and patch approval, not a custom launcher.
The user entering a nonempty request authorizes the actual model run.

```sh
export ICODE_M4_RUN="$PWD/docs/experiments/milestone4/live-repair-2026-11-29-nw_1ri86"

if .venv/bin/python -B - "$ICODE_M4_RUN" <<'PY'
from pathlib import Path
import hashlib, json, sys
from harness.test_integrity import TestBaseline
from harness.workspace import Workspace
run = Path(sys.argv[1])
metadata = json.loads((run / "experiment.json").read_text())
assert hashlib.sha256((run / "workspace/factorial.py").read_bytes()).hexdigest() == metadata["seeded_sha256"], "Workspace is no longer the prepared starting version."
TestBaseline.capture(Workspace(str(run / "baseline"))).verify(run / "workspace")
for filename, digest in json.loads((run / "evidence/protected-before.json").read_text()).items():
    assert hashlib.sha256(Path(filename).read_bytes()).hexdigest() == digest, filename
print("Prepared source, unchanged tests, main demo, harness and M3 evidence verified.")
PY
then
  ICODE_M4_LOG="$(mktemp "$ICODE_M4_RUN/logs/qwen-terminal-XXXXXX")"
  chmod 600 "$ICODE_M4_LOG"
  printf 'Terminal log: %s\n' "$ICODE_M4_LOG"
  (
    umask 022
    /usr/bin/script -q "$ICODE_M4_LOG" "$PWD/.venv/bin/python" -B -m harness.cli \
      --mode tools \
      --model qwen/qwen3-coder-next \
      --workspace "$ICODE_M4_RUN/workspace" \
      --max-model-calls 6
  )
else
  printf 'Precheck failed; the model was not started. Preserve this experiment.\n'
fi
```

The umask is scoped to the CLI subprocess so its non-root Docker user can read
the temporary input directories. The pre-created log stays mode 600, and logs/
is private and locally ignored via this experiment's .gitignore. Never use a
record-all-keystrokes option for credential entry. Raw logs can contain local
paths; keep them local and prepare reviewed redacted publication copies later.

## At You >, paste this single line
The same line is saved in `request.txt`. It does not reveal the seeded defect or
its repair and does not supply a patch.

```text
Start by running the existing tests. Find and fix the bug in factorial.py while preserving all existing behavior, including the CLI and verbose output. Keep all tests and their fixtures unchanged. Show me the proposed change for approval, and finish only after the full test suite passes.
```

Inspect Preview and enter y only for an acceptable minimal source repair. The
normal harness must first show the failing test run, then the patch and automatic
full-suite result. On success, expect 30 passed/0 failed, Verification: passed,
and no more than 6 model attempts. Stop reason is independent of verification;
script/CLI process exit alone is not proof that tests passed. A failed/limited
run remains failed/unverified evidence, not a successful demonstration.

Preserve the log and final workspace even on failure. Do not reset this workspace
or overwrite logs. An additional experiment needs a fresh copy if files changed.
No main-demo promotion, commit or push is authorized by these instructions.

## After the live run: record an independent offline result
This command makes no model or tracing request; generated code runs only in the
existing isolated Docker runner. It preserves a unique JSON result even on test
failure, checks the prepared test baseline and confirms protected files stayed
unchanged. It does not edit source or tests.

```sh
(
  umask 022
  .venv/bin/python -B - "$ICODE_M4_RUN" <<'PY'
from dataclasses import asdict
from pathlib import Path
import hashlib, json, os, sys, tempfile
from harness.docker_test_runner import run_demo_tests
from harness.test_integrity import TestBaseline
from harness.workspace import Workspace
run = Path(sys.argv[1])
fixed = TestBaseline.capture(Workspace(str(run / "baseline")))
fixed.verify(run / "workspace")
result = run_demo_tests(Workspace(str(run / "workspace")), test_baseline=fixed)
fd, filename = tempfile.mkstemp(prefix="post-run-", suffix=".json", dir=run / "evidence")
with os.fdopen(fd, "w") as output:
    json.dump(asdict(result), output, indent=2)
print("Saved:", filename)
print("Result:", result.status, result.reason, result.counts)
for path, digest in json.loads((run / "evidence/protected-before.json").read_text()).items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest, path
fixed.verify(run / "workspace")
assert result.status == "passed" and result.counts == {"passed": 30} and result.cleanup_ok, "Repair is not verified. Preserve the result and log."
PY
)
```

Check the printed trace ID in the student's Respan dashboard. Observe an explicit
run_tests span with failed test metadata, then apply_diff with
test_trigger=after_apply_diff and passed test metadata. The workflow's final
verification_status should be passed. Confirm actual model calls/limit and tool
ordering. Ingestion acceptance alone is not dashboard evidence. This preparation
does not claim that any of these live observations has occurred.
