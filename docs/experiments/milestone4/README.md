# Unit-test verification and repair: closure

Date: 2026-11-29. M4 functionality is verified and ready for student review.
Commit/push and the final video/submission remain pending; no later milestone is
claimed complete. The official assignment is the local instructor PDF, Exercise 1,
page 3 (M4) and page 4 (video). [ADR 009](../../decisions/009-isolated-unittest-verification.md)
records the six approved design decisions and staged implementation.

## Delivered scope and requirement evidence

| M4 requirement | Implementation and verification |
| --- | --- |
| Demo unit tests and fixed command | 30 standard-library unittest cases: factorial, route-count, invalid CLI inputs and legacy verbose behavior; structured collector retains normal unittest output. |
| Model-callable test tool | Native run_tests takes only an empty object; existing Docker runner returns a validated JSON report, stdout/stderr and exit code with the original tool_call_id. Matching IDs and next-call feedback are covered by mocked integration tests. |
| Full suite after edits | Every successful tools-mode apply_diff runs the suite automatically; the successful live terminal shows the command and 30/0 result immediately after publication. Cancellation does not run tests. |
| Counts and useful failures | The initial live run shows 20 passed/10 failed, failed test names/messages and exit 1; successful verification shows 30/0 and exit 0. Success callbacks are counted directly. |
| Repair using unchanged tests | The final source contains only the upper-bound repair. The baseline, experiment and main-demo test manifests match. Further repair after an applied failing edit is also verified with mocked model responses. |
| No false success | passed/failed/unverified and publication/stop reason are separate. Tests cover missing/invalid reports, empty suites, load failures, infrastructure errors and stale code. |
| Displayed timeout and isolation | Fixed five-second suite timeout; disposable Docker, no network or secrets, non-root UID/GID 65534, read-only inputs/root, bounded output and resources, checked cleanup. |

The in-container command is:

```sh
python -I -B /collector/test_runner.py --start-directory /demo/tests --top-level-directory /demo --report /tmp/report.json
```

`/demo` and `/collector` are container paths. Model file tools use paths relative
to the selected workspace, such as `factorial.py`.

## Live attempts, including failures

All attempts used the regular CLI and a six-call ceiling. The student performed
the model calls; closure made no OpenRouter or Respan requests.

| Model / published terminal log | Calls | Outcome |
| --- | --- | --- |
| [Qwen attempt 1](live-repair-2026-11-29-nw_1ri86/published-logs/qwen-terminal-0qVM6g) | 6/6 | Five 20/10 test runs, one invalid_path read, no edit; call_limit, Verification: failed. |
| [Qwen attempt 2](live-repair-2026-11-29-nw_1ri86/published-logs/qwen-terminal-4BeWD0) | 1/6 | api_error before any tool; no edit, Verification: unverified (not_run). |
| [DeepSeek V3.2](live-repair-2026-11-29-nw_1ri86/published-logs/deepseek-terminal-1djXst) | 6/6 | Initial 20/10; incorrect patch cancelled; correct patch approved; automatic 30/0; model_finished, Verification: passed. |

Exact model IDs and traces:

- Qwen: `qwen/qwen3-coder-next`, traces `6ca761824ecf4fc28d8d910d457bb231`
  and `c5e5fe3f1b2f486dbf6d051d738742e8`.
- Successful model: `deepseek/deepseek-v3.2`, trace
  `0d6afa0206dd4ade9c6e3590622327ce`.

The first Qwen read argument was not recorded; its exact rejected path is unknown.
Local probes succeeded with factorial.py. Container paths and duplicated traceback
feedback are possible usability contributors, not demonstrated causes. The second
Qwen error cannot be classified as budget, availability, usage limit, network or
invalid request: its HTTP status and exception details were not retained.

The successful request added a procedural instruction to read factorial.py after
the first test run. It did not reveal the repair. The model first proposed adding
a second loop after return, leaving the faulty loop intact. The student cancelled
that structurally applicable but functionally incorrect patch. The next proposal
replaced the loop upper bound and was approved. There was no automatic test
between cancellation and the next proposal. After the automatic pass, one more
read succeeded before model_finished. Applied and cancelled are both yes because
they describe different proposals. No rollback or manual source repair occurred.

Elapsed time, tokens, cost and course balance before/after are unavailable in these
terminal records. No values were inferred from call count or file timestamps.
The exploratory attempts changed prompt/model and are not the controlled M7
comparison. Respan ingestion is accepted in all three logs; an M4 dashboard
observation or screenshot has not been provided and is not claimed.

## Source, test and evidence integrity

The final experiment factorial.py is byte-identical to the correct baseline and
the unchanged main demo. Its only change from the seeded version is
`range(2, n)` to `range(2, n + 1)` in factorial(). The independent verbose loop
and original lack of terminal newline are preserved.

- [Verified source change](closure-2026-11-29/verified-source-change.diff),
  reconstructed by comparing the verified seeded bytes with the saved final file;
  this is not an exact raw model-argument capture.
- [Integrity results](closure-2026-11-29/integrity-verification.json): all 104
  protected files match, including 88 M3 evidence files; test path/content hashes
  match baseline and main demo. Before/after checks are not a continuous OS audit.
- [Run inventory](closure-2026-11-29/run-inventory.json) and
  [publication index](live-repair-2026-11-29-nw_1ri86/published-logs/index.json)
  preserve outcomes, trace IDs and original/publication SHA-256 hashes.
- Original terminal files remain local and ignored under logs/. Publication copies
  replace only the absolute repository root with `<REPO_ROOT>`; terminal CRLF and
  backspace bytes are retained. No original log was rewritten.
- Original experiment.json and its README describe preparation, including the
  historical prepared_not_run_with_model status. This closure and run inventory
  record the later student runs without rewriting those preparation records.

## Closure checks

All **371 harness tests passed**, with no errors, failures or skips. The suite
used existing model/Respan/Docker mocks; closure additionally blocked actual HTTP
via requests.sessions.Session.send and disabled dotenv loading. No demo code ran
on the host. Normal reproduction command:

```sh
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B -m unittest discover -s tests -v
```

See the [full output](closure-2026-11-29/harness-tests.txt) and
[summary](closure-2026-11-29/harness-tests-summary.json).
An independent run of the saved final workspace through the existing Docker
runner returned **30 passed, exit 0, cleanup_ok=true**:
[JSON result](closure-2026-11-29/final-docker-verified-result.json) and
[unittest output](closure-2026-11-29/final-docker-verified-stderr.txt).
The first closure check could not access the Docker socket inside Codex's sandbox
and returned unverified/docker_unavailable; that
[failed check](closure-2026-11-29/final-docker-result.json) is preserved. Retrying
with the permitted local socket access succeeded; it made no network API call.

[Security audit](closure-2026-11-29/security-audit.md) and
[proposed Git paths](closure-2026-11-29/git-paths.txt) define the review scope.
There were no closure-time runtime/test changes, staging, commit or push.

## Video and remaining submission work

Use `TestFactorialFunction.test_two_includes_the_upper_bound`: expected
factorial(2)=2, while the seeded version returns 1. Show its source, the initial
failing command/message, both Preview decisions, the accepted one-line repair
and the automatic 30/0 result with the five-second timeout visible. Keep the
recorded final workspace intact; any new demonstration needs a separate copy.
Never reset or mutate this evidence to recreate the initial failure.

The remaining final-video requirements for multi-file search, embeddings,
acceptance-test comparison and the personal feature belong to M5-M7. Record any
manual dashboard observation separately with attribution. Review the proposed
files and approve saving a working Git revision before declaring the milestone
fully saved; commit and push require explicit approval.
