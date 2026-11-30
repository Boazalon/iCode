# Prepared first M5 live source split

Date: 2026-11-29. Status: READY, NOT RUN WITH A MODEL.

## Goal and starting state
Use iCode itself to split the existing calculator into exactly two non-test
Python sources: reusable mathematics and command-line parsing/presentation.
Preserve every existing command, public import, verbose output, error and exit
status. Add no calculator features yet. Codex has not performed the split.

`baseline/` and `workspace/` are separate byte-identical copies of the correct
main demo: one source file and the two existing test files. Pass only workspace/
to the CLI. The baseline, request, precheck and evidence remain outside model
access. No test was added or altered. Source/test hashes and the test-manifest
digest are recorded in experiment.json. The harness includes the approved,
uncommitted discovery/create_file work; protected-before.json captures the
exact current harness, harness tests, main demo and decision-document bytes.

The English request in request.txt describes behavior without filenames or
source text. It requires discovery, a literal search and initial tests, then
create_file and a read_file/apply_diff edit with approval. Existing tests launch
the CLI with Python -I; the agent must preserve those invocations and existing
public imports while splitting modules. No import workaround or source solution
has been prewritten by Codex.

## Real Docker preflight
- The first sandboxed attempt could not access Docker and is preserved as
  evidence/preflight-jvtipem9.json: unverified/docker_unavailable, no tests run.
- Retrying with permitted local Docker access passed all **30 tests**, exit 0,
  cleanup_ok=true. See evidence/preflight-4mt117cp.json and its stdout/stderr
  siblings. Metadata retains both attempts; no failed attempt was overwritten.
- Used the existing run_demo_tests runner: pinned local image, --pull=never,
  --network none, cleared container environment, non-root user, read-only inputs
  and filesystem, resource/output bounds and the existing five-second timeout.
  The source/tests ran only in Docker, never on the host. No image was pulled.
- Preflight made no OpenRouter or Respan request; actual requests HTTP transport
  was blocked. dotenv was not loaded. All 55 protected file hashes, the original
  source bytes and test manifests still match after the Docker run.

To repeat only the offline preflight from the repository root (requires access
to the local Docker daemon), use:

```sh
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B docs/experiments/milestone5/split-demo-2026-11-29-2pl7m4t0/preflight.py
```

Each attempt saves a unique result. This script refuses an already changed
workspace; after a live source edit, preserve this experiment instead of resetting
it. A later independent post-run verification must use the unchanged baseline
test manifest against the saved final workspace.

## Launch from the repository root
Docker must be running with the cached pinned image. Configure the ordinary
OpenRouter and separate Respan credentials using the existing local environment
or ignored .env setup; do not display keys. Their presence/validity, current
DeepSeek availability/pricing and the Respan dashboard were not queried during
preparation. Check course balance before and after the live experiment.

This command has NOT been executed. It starts the regular CLI, not a custom
agent or alternative test loop. A nonempty request at You > starts real calls.
The launch precheck makes no API call and refuses changed prepared inputs or
protected main/harness files. It never resets a source or overwrites a log.

```sh
(
  set -e
  ICODE_M5_RUN="$PWD/docs/experiments/milestone5/split-demo-2026-11-29-2pl7m4t0"
  PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B "$ICODE_M5_RUN/check_ready.py"
  ICODE_M5_LOG="$(mktemp "$ICODE_M5_RUN/logs/deepseek-terminal-XXXXXX")"
  chmod 600 "$ICODE_M5_LOG"
  printf 'Terminal log: %s\nRequest to paste at You >:\n' "$ICODE_M5_LOG"
  cat "$ICODE_M5_RUN/request.txt"
  umask 022
  /usr/bin/script -q "$ICODE_M5_LOG" "$PWD/.venv/bin/python" -B -m harness.cli \
    --mode tools \
    --model deepseek/deepseek-v3.2 \
    --workspace "$ICODE_M5_RUN/workspace" \
    --max-model-calls 8
)
```

At You >, paste the single line printed from request.txt. Review each Preview
before approving. For the new file check that it contains only the reusable
mathematics; for the original source check delegation/import compatibility and
unchanged CLI behavior. A creation and a later edit each require their own y/yes.
An applied write is not verification: inspect the automatic full-suite results.

The existing terminal recorder retains interactive approvals and output. A unique
mode-600 log is created in the mode-700 ignored logs/ directory. Raw logs may
contain private local paths; keep them local and prepare reviewed redacted copies
for publication later. Do not enter credentials while recording.

## What counts as a successful experiment
- Exactly two non-test source files, with a source creation and an edit performed
  by iCode, not by manual repair or Codex. All test path/content hashes unchanged.
- Full suite passes 30/30 on the saved final workspace; preserve failures,
  cancellation and unverified outcomes if the agent does not finish successfully.
- No more than eight attempted model calls. Check stop reason and Verification
  separately; process exit alone does not establish success. A last-budget result
  can be verified locally without another model turn.
- In Respan, observe a search_text result linked to its requesting model span and
  tool-call ID. feedback_in_model_request must be true to demonstrate feedback
  included in a later attempted request. Observe create_file and apply_diff test
  triggers/outcomes as well. Accepted ingestion alone is not dashboard evidence.

Preserve the final workspace and raw log even after failure. Do not rerun a changed
copy as a clean experiment. No promotion to the main demo, test changes, commit
or push is authorized by this preparation. This is the first structural split,
not a claim that the whole calculator extension or M5 is complete.
