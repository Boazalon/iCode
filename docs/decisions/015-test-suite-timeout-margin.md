# 015: Allow fifteen seconds for isolated demo test execution

## Date
2026-11-30

## Status
Accepted by the student's conditional authorization: verify the same 44 tests
repeatedly with fifteen seconds, then update minimally if results are stable.
Three consecutive unchanged-input runs completed with 31 passed / 13 expected
missing-feature failures, complete identical reports and successful cleanup.
No API calls, commit or push are authorized. Implementation commit: none.

## Context
The three most recent Docker runs of the approved final-LF baseline stopped
under the five-second execution limit. Each had identical source/test hashes,
reported timeout rather than a completed test failure, and cleaned up correctly.
Their last output was at different legacy CLI tests near the end of the suite.
Lifecycle duration includes Docker setup and cleanup; it is not the test timeout.

Three measurements with explicit timeout_seconds=15 before changing production
code produced complete, byte-identical reports. Docker attach times were 4.312,
3.971 and 3.983 seconds; collector times were 3.580, 3.561 and 3.557 seconds.
These fit even five seconds under the measured load: the evidence supports
variable timing and extra margin, not proof of a deterministic five-second bug
or proof that the deadline change alone caused the successful runs.

## Considered Options
| Option | Advantages | Disadvantages |
| --- | --- | --- |
| Keep five seconds | Tight bound, unchanged setting | Three recent full-suite attempts were unverified |
| Set the shared default to fifteen seconds | One runtime line; consistent explicit/automatic tests and CLI display | A stuck suite may run ten seconds longer |
| Add per-experiment settings or weaken tests/resources | More tuning choices | Extra configuration or changed comparison conditions; unnecessary here |

## Decision
- Change only DEFAULT_TIMEOUT from 5 to 15 in harness/docker_test_runner.py.
  The existing dataclass/function defaults and tool-loop event metadata use it.
  Existing CLI code continues displaying the actual timeout. Do not add a flag.
- Retain the fixed test command, test/source bytes, diff editor, call limits,
  isolation, CPU/memory/process/output bounds, timeout handling and cleanup.
  Git operation timeouts and Respan HTTP timeouts remain unchanged.
- Use fifteen seconds for the next M5 run and both future M7 model families.
  Refresh only this unused experiment's approved runner hash and preparation
  record. Preserve the original five-second reports and earlier experiment records.
- Do not change test files. Two existing Harness tests contain literal five-second
  expectations for create_file event/CLI output; record any resulting assertion
  failures transparently rather than hiding them or altering production behavior.

## Rationale
This is a bounded execution margin for the unchanged suite under local Docker
scheduling, not a change to acceptance criteria. Thirty-one passing tests and
thirteen real failures remain the correct pre-feature result. Missing reports
and timeouts still leave an edit unverified. A complete report is not feature
success when its test failures remain.

## Consequences
- The same default applies to explicit run_tests and automatic post-edit tests,
  including future comparisons. All other safety boundaries stay intact.
- Fifteen seconds cannot guarantee completion under arbitrary load or a hung
  test. Preserve actual status/counts and cleanup on every attempt.
- The two stale Harness expectations require separate authorization to update;
  they do not justify modifying the demo tests or concealing regression results.
- This decision supersedes the current default in ADR 009 and the unresolved
  timing status recorded during ADR 014 preparation. Those historical results
  retain their original meaning.

## Verification
See combinations-lf-2026-11-30/evidence/timeout-15-review-2026-11-30 for the
three pre-change explicit-timeout reports, post-change default run, CLI checks,
Harness regression results and unchanged-input hashes. Live run not started.
The fourth real Docker run used the updated default and completed with the same
31/13 result, identical report, 4.635-second attach time and successful cleanup.
The unchanged offline Harness suite ran all 465 tests: 463 passed and the two
documented create_file tests failed only on their old literal 5 expectations.
The CLI's actual output shows 15 seconds. No test assertions were changed.
