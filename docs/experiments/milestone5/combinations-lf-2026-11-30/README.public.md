> Historical preparation notes. The live run has since succeeded; see [closure](closure-2026-11-30/README.md). Personal checkout path removed; original README.md remains local and byte-identical.

# Final-LF combinations experiment

Prepared 2026-11-30; live model run not started.

## Frozen inputs and provenance

This is a new pre-feature baseline. The original combinations-2026-11-29-85wxjhl_
baseline, used workspace, request, experiment records, failed runs, private captures
and single-use marker are preserved unchanged. The only source differences from
that baseline are one appended LF byte in calculator.py and one in factorial.py.
The main demo received the same two byte additions. No combinations calculation
or command has been implemented during preparation.

All three visible test files and request.txt are byte-identical to the old baseline.
There are 44 visible tests: the original 30 plus the existing 14 combinations tests.
The main demo retains only its original 30 tests. baseline/ and workspace/ are
independent clean copies. No Harness code or existing tests were modified.

| Source | Bytes before → after | Previous SHA-256 | New SHA-256 |
| --- | --- | --- | --- |
| calculator.py | 447 → 448 | `12fcea8210595be49a32fb4569594763a5fca26835a1e51c2415ecbcdaf53a7e` | `4ab63f60dd6c2f2b8ecde49ac8f506520ca5747d594f51e492c8972c66564bfc` |
| factorial.py | 1300 → 1301 | `965271a35c7036f909d6af912667df2bc6594b9ebed6778a947c71f3b33eac04` | `b0c9a9b2bede4a57e3b9e3d5fa2f6d13aa823cc3e0fa6842e3872a4b4460c4ab` |

Request SHA-256: `ffe1400296b15e32c266e0cb40a4b36d65604238c390e2eab235c1b5aebab408`.

See source-versions.json, next-recovery-run.json and
[ADR 014](../../../decisions/014-final-lf-demo-source-baseline.md).

## Verification

### Current fifteen-second default (2026-11-30)
The authorized follow-up changed only the shared runner DEFAULT_TIMEOUT from 5
to 15. Three consecutive explicit fifteen-second Docker runs and a fourth run
using the actual updated default all completed: 31 passed / 13 expected feature
failures, exit 1, byte-identical full reports and successful cleanup. Docker attach
times were 4.312, 3.971, 3.983 and 4.635 seconds. These measured times are under
five seconds; they support margin against variable local scheduling rather than
proof that changing the deadline alone caused success. Source/tests/request are
unchanged. The CLI still prints the command and actual fifteen-second limit.

Evidence is in evidence/timeout-15-review-2026-11-30. The earlier five-second
results below remain historical evidence. Current configuration and the approved
runner hash were refreshed; their pre-change record is preserved in that folder.
The live launcher remains unused. Both future M7 model families must use the
same fifteen-second limit, as well as identical baseline, request, visible tests,
tools and call ceiling. See [ADR 015](../../../decisions/015-test-suite-timeout-margin.md).

The complete offline Harness regression ran unchanged: 463 passed, two failed
because they assert literal five-second create_file metadata/CLI output. Actual
output is fifteen seconds. No test was modified; this is not a fully green
Harness regression. The remaining timeout, isolation and cleanup checks passed.

### Initial five-second preparation (preserved history)
Executed results are in evidence/verification.json and the individual Docker
reports. The main demo completed with 30/30 passing. All three current attempts
on the 44-test workspace hit the unchanged five-second timeout, with successful
cleanup; their counts remain unavailable and their status is unverified.

The prior temporary-only LF review completed the 44-test suite with 31 passing /
13 missing-feature failures. Its runner source fingerprint and test fingerprint
match this prepared workspace exactly. That full report is preserved separately
as evidence/prior-identical-lf-44-docker.json and is not relabeled as a current run.
Thus exact input integrity and prior behavior are verified; current timing within
the live runner's five-second limit is not. The 13 expected feature failures must
not be presented as a completed feature. No tests, timeout or isolation setting
were changed to obtain different results. This launcher checks hashes, not a new
Docker preflight; launching it does not imply those timing failures were resolved.

The two actual DeepSeek diffs from recovery-capture-pzkkucg7 were replayed on
temporary copies of this new baseline with their raw bytes unchanged, using the
existing editor and explicit simulated manual approval. Exact private capture
was checked there; the real new logs/ directory and single-use marker remain unused.
No generated code was executed on the host and no provider call was made.

## Private one-use capture

capture_recovery_next.py is a byte-identical copy of the prior experiment-only
launcher, with its own new model/workspace configuration. It runs the existing
tools loop with DeepSeek V3.2 and twelve model calls. It checks source, tests,
request and approved Harness/launcher hashes before starting. Every actual edit
still requires manual approval and triggers the existing automatic full test suite.

Local raw/processed diffs, read snapshots, Git diagnostics and metadata go to
unique mode-700 directories under logs/, with mode-600 files. logs/ is Git-ignored
and outside model workspace access. Bounds remain 32 attempts, 128 KiB per diff
representation, 256 KiB per snapshot and 8 MiB total; capture failure cannot repeat
or prevent an edit. No extra source is exported to Respan.

logs/recovery-next.started is created exclusively when the run starts; the
launcher refuses reuse after a started/aborted run. Preserve all resulting logs
and captures. Never delete the marker or reset this workspace to disguise a retry.

## Launch from the repository root

The command below has not been executed. Docker and the existing private provider
configuration must be available. Paste the unchanged request at You >.

```sh
(
  set -e
  # Start this subshell from the repository root.

  ICODE_M5_RUN="$PWD/docs/experiments/milestone5/combinations-lf-2026-11-30"
  ICODE_M5_LOG="$(mktemp "$ICODE_M5_RUN/logs/deepseek-lf-terminal-XXXXXX")"
  chmod 600 "$ICODE_M5_LOG"
  printf 'Log: %s\n' "$ICODE_M5_LOG"

  umask 022
  /usr/bin/script -q "$ICODE_M5_LOG" /bin/sh -c '
    stty -icanon min 1 time 0
    exec "$@"
  ' sh "$PWD/.venv/bin/python" -B "$ICODE_M5_RUN/capture_recovery_next.py"
)
```

## Future M7 boundary

Use this new baseline as the selected starting version for the next M5 task
and, later, for both M7 model families. Each family needs its own independent
clean copy, the same byte-identical request, visible tests, tools and call limit.
Prepare the extra hidden acceptance input outside all workspaces/prompts/indexes
before those runs, and execute it only after both stop in the same isolation.
No hidden acceptance input or M7 model run is prepared/executed here.
Both future model runs must use the same fifteen-second suite timeout from
ADR 015, including explicit and automatic post-edit checks.

Old failures remain failures on older source bytes. This is not an unchanged-input
comparison against them. LF resolves the observed missing-EOF-marker obstacle,
not arbitrary bad context or future model errors. M5 completion still needs the
actual model two-source change, tests and search-result trace.

## Request to paste

```text
Extend the existing calculator with a command named combinations taking two integer arguments n and k. It must print only the exact integer number of ways to choose k items from n distinct items without regard to order, followed by one newline, and exit successfully. For example, combinations 5 2 prints 10. Choosing zero items or all available items yields 1, including choosing zero from zero. Choosing more items than are available yields 0. Support large exact integer results and explicit plus signs on integer inputs. For either negative argument, print Argument must be non-negative on stderr and exit 1 with no stdout. For either non-integer argument, including fractional text, print Argument must be an integer on stderr and exit 1 with no stdout. Missing or extra arguments must print a usage message on stderr and exit 1 with no stdout. Keep the existing two-source separation: expose a reusable function named combinations, taking n and k, in the mathematical component, and add command parsing and delegation in the command-line component. This requires changing both existing source components; do not create extra source files or implement calculation in the CLI. Preserve all existing behavior, public imports, factorial commands, route-count output, verbose steps, error messages and exit codes, including execution with Python -I. Use list_files and search_text to discover the relevant code, read the sources and visible tests, and run the full test suite before editing. Keep all tests and fixtures unchanged. Use read_file and apply_diff with manual approval for each source change, rely on the automatic full-suite feedback and finish only after all visible tests pass. Use the standard library only and avoid unrelated changes.
```
