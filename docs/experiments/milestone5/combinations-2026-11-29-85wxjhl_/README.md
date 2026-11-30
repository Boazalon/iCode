# Prepared two-source combinations task

Date: 2026-11-29. READY FOR A FUTURE LIVE RUN; NO FEATURE IMPLEMENTATION OR MODEL
CALL HAS BEEN PERFORMED BY CODEX.

## Behavior and file separation
Add `combinations n k`: the exact number of unordered k-item selections from n
distinct items. `combinations 5 2` prints `10` and one newline. Selecting zero or
all items gives 1, including 0 from 0. The student explicitly approved 0 for k > n.
Negative/non-integer arguments are rejected using the existing error wording;
wrong argument counts produce usage on stderr and exit 1, without stdout.

The request requires a reusable combinations function in the current mathematical
component and command parsing/delegation in the CLI component. Both existing
source files must change; an extra source file or a CLI-only implementation is
outside this task. No algorithm, formula or implementation is provided. Preserve
every existing command/output/import and the Python -I CLI invocations.

## Prepared copies and visible tests
- `baseline/` is the frozen pre-feature starting version for reproducibility and
  future M7. `workspace/` starts byte-identical and is the only model workspace.
- Both sources are exact copies of the iCode-created split promoted to the main
  demo. They contain no combinations function or command. Codex copied bytes
  without implementing, stubbing or repairing calculation code.
- Both experiment copies contain the original 30 tests, unchanged, plus the
  same new `tests/test_combinations.py`. No new test was added to the main demo.
- The new file has nine direct math tests: empty selection, zero/all/one item,
  small known counts, symmetry, an exact large integer and k > n. Five real CLI
  subprocess tests cover ordinary output, k > n, a negative argument, non-integer
  text and extra arguments. This is representative coverage, not an exhaustive
  input matrix. Full negative/non-integer/arity requirements remain in the request.
- `request.txt` is one English behavior-only paragraph with no source filenames,
  source code or formula. It asks for tool discovery/search and tests before
  editing, separate approved source edits and automatic full-suite feedback.
- experiment.json records every prepared source/test hash, the visible manifest,
  request hash, default model and eight-call ceiling. Evidence and raw logs stay
  outside the model workspace; logs/ is private and ignored by Git.

## Real Docker preparation results
All original 30 tests passed independently on the final split workspace and on
the promoted main demo; see the preceding split closure. The 431 harness tests
also passed with dotenv disabled and actual HTTP blocked.

For this new experiment, the original and new tests ran only through the existing
isolated Docker runner, with the same five-second timeout, no network or secrets,
non-root execution, pinned cached image, read-only inputs and bounded resources.

The first draft (26 added tests) and the intermediate draft (18 added tests)
timed out. Both unverified results and their output are preserved under evidence/.
The final draft retains all mathematical edge cases and representative real CLI
checks instead of duplicating every math case through another subprocess. Original
tests, runner settings and source remained unchanged throughout preparation.
The selection history/draft hashes are in evidence/test-preparation.json.

The **final 44-test suite completed** with **31 passed/13 failed, exit 1,
cleanup_ok=true**: evidence/final-red-docker-result.json and stdout/stderr siblings.
All 30 original tests pass. The 13 failures are new feature expectations; the
new generic extra-argument rejection test already passes under the old CLI.
This is an intentionally red feature baseline, not a completed implementation.
Success after the live task requires **44 passed**, plus review of changes in
both source files and unchanged test hashes.

## Launch later, from the repository root
The following command has NOT been executed. Docker must be running with the
cached image; existing OpenRouter and separate Respan credentials must be
configured privately. No credentials, model availability/prices, account balance
or dashboard were queried during preparation. Check course balance before/after
the actual live run, not by displaying secrets in the terminal recording.

```sh
(
  set -e
  ICODE_M5_RUN="$PWD/docs/experiments/milestone5/combinations-2026-11-29-85wxjhl_"
  PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B "$ICODE_M5_RUN/check_ready.py"
  ICODE_M5_LOG="$(mktemp "$ICODE_M5_RUN/logs/deepseek-terminal-XXXXXX")"
  chmod 600 "$ICODE_M5_LOG"
  printf 'Log: %s\nRequest to paste at You >:\n' "$ICODE_M5_LOG"
  cat "$ICODE_M5_RUN/request.txt"
  umask 022
  /usr/bin/script -q "$ICODE_M5_LOG" "$PWD/.venv/bin/python" -B -m harness.cli \
    --mode tools --model deepseek/deepseek-v3.2 \
    --workspace "$ICODE_M5_RUN/workspace" --max-model-calls 8
)
```

At You >, paste exactly the request printed from request.txt; do not prepend
filenames, source or a proposed patch. Review both source previews. Do not alter
tests or repair source manually after a failed attempt. Keep final workspace/logs
on failure as well as success. Never reset a used experiment as if it were clean.
The precheck deliberately refuses a changed starting copy and never calls APIs.
Raw mode-600 logs stay in a mode-700 ignored directory; publish only reviewed,
redacted copies later.

## M5 evidence and later M7 reuse
For M5, observe search_text evidence in Respan linked to its model span/call ID,
then both source changes and the automatic suite results. An ingestion receipt
or process exit is insufficient proof of dashboard content or task success.

For M7, use **fresh copies of baseline/**, not this live workspace after the
feature has been implemented. Preserve request/visible-test hashes. Before both
comparison runs, write one additional acceptance test for an input covered by
the request and keep it outside both workspaces, prompts and search indexes.
No acceptance input/test has been selected or published in this preparation.
Run it only after both models finish, using the same isolated environment.
Use two model families with the same final harness/tools, request, visible tests,
clean source revision and call ceiling. Record failures, unavailable measurements
and both independent acceptance results rather than treating this preparation
as a model comparison. Follow milestone order; no M6/M7 implementation is added.

No main-demo feature/test change, API call, commit or push was performed here.
