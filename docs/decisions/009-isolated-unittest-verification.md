# 009: Verify demo edits with isolated unittest results

## Date
2026-11-29

## Status
Accepted through the student's six design reviews and explicit implementation
instructions. Steps 1 (demo tests) and 2 (structured collection) are approved.
Steps 3–5 (isolated execution, protection and explicit testing) are approved.
Step 6 and its mocked system verification are approved. The separately authorized
live repair was performed by the student with DeepSeek V3.2 and verified during
closure: unchanged tests improved from 20 passed/10 failed to 30 passed/0 failed.
M4 functionality is verified; saving the working revision in Git awaits approval.
No commit or push is authorized; implementation commit reference: none.

## Context
Exercise 1, M4 requires demo unit tests, a test tool, full-suite verification after
edits, human-readable results and output/exit status returned to the model. Repairs
must use unchanged tests. Missing tests, launch failures and timeouts leave edits
unverified. Generated code and tests run without network or secrets in a disposable
environment. M5 grows the same demo across files; M7 compares two models with the
same visible tests and a separate acceptance test hidden until both runs finish.

The native-tool loop already enforces model-call limits and matching tool-call
IDs. FilePatch retains Preview, explicit approval, byte comparisons and atomic
replacement. WorkspaceTools consumes a target's read snapshot after publication.
These controls must remain intact. The current demo is factorial/route-count;
the full RoutePlanner in ADR 008 remains planning material.

## Considered Options
| Decision | Alternatives and trade-offs | Accepted direction |
| --- | --- | --- |
| Test framework | unittest is standard-library and matches harness tests; pytest offers convenient parameterization/fixtures but adds a dependency. Both can run offline in a prepared image. | unittest. |
| Isolation | A venv does not isolate untrusted execution; a VM provides stronger separation at greater operational cost; existing Docker checks already provide bounded disposable execution. | Reuse the Docker isolation approach. |
| Reporting | Parsing console output is brittle; an external report library adds a dependency; native result callbacks preserve structured outcomes. | TextTestRunner plus a TextTestResult subclass and a separate JSON file. |
| Test trigger | Model-only execution can be omitted; verification only at loop exit delays feedback; mandatory post-edit checks provide immediate evidence. | Explicit run_tests plus automatic full-suite execution after each applied diff. |
| Repair | Rollback may discard useful partial multi-file changes; version-selection machinery is unnecessary now. | Retain approved edits and repair through the existing bounded loop. |
| Test protection | Tests outside the workspace need another exposure mechanism; writable visible tests weaken repair evidence. | Visible workspace/tests, protected from edits, integrity checks and read-only execution copies. |

## Decision
### Implemented scope: structured collection
Use only the standard library. StructuredTestResult calls super() in every
overridden callback and records JSON-safe strings rather than exception objects.
run_suite uses TextTestRunner and an explicit report path; it never contacts a
service, starts Docker or changes source. The standalone entry point discovers
tests and writes the same report. Execute it on model-generated code only inside
the authorized isolated environment.

Schema version 1 has exactly these top-level fields:
- schema_version: integer 1.
- complete: collection/execution completed without loader, fixture or runner
  issues, interruption, early stop or missing terminal test outcomes. This is
  not an assertion that any test passed.
- tests: one record per startTest callback, with id, outcome and issues.
- subtests: separate callback records with parent_id, id, outcome and issues.
- suite_issues: loading, class/module fixture, runner and incomplete-run issues.

Outcomes are passed, failed, error, skipped, expected_failure,
unexpected_success and incomplete. Issues carry kind plus exception_type,
message and traceback for exceptions, or reason for skips. A subtest outcome
also affects its parent. Parent precedence is error > failed >
unexpected_success > skipped > expected_failure > passed > incomplete. In
particular, a later parent addSuccess cannot erase a skipped subtest.
Repeated diagnostics do not create additional parent records. Successful tests
come from addSuccess, not subtraction from testsRun.

Class/module fixture issues may occur without startTest and belong in
suite_issues. TestLoader.errors are also recorded explicitly. unittest can run
synthetic error placeholders after discovery failure; their ordinary callback
records remain visible, but complete is false and they cannot establish a
success or a count of successfully executed real tests. No private unittest
class names or result internals are used to recognize them.

The runner disables failfast by default. complete checks the original suite
count, stop callbacks and stop state. An empty suite may be complete with an
empty tests list. All-skipped suites may also complete; neither is verified.
The standalone exit policy is 0 only for a nonempty complete suite whose parent
and subtest outcomes are all passed, 1 for completed functional failures/errors
or unexpected successes, and 2 for incomplete or unverified runs (including
skips/expected failures). unittest's own wasSuccessful() is not redefined.

JSON is written to a new file, never extracted from stdout/stderr. An existing
report is rejected before executing tests, preventing accidental reuse of stale
results. Interruptions propagate after a best-effort incomplete report. Process
termination can leave an empty/missing report; the future host must reject it.
The collector itself does not implement host-side report validation, output
bounds, timeout enforcement or Docker lifecycle management; those now belong
to the separate step-3 component below.

### Implemented scope: Docker verification (step 3)
`harness/docker_test_runner.py` exposes `run_demo_tests(Workspace, ...)` without
changing the CLI, tools, loop or collector. It uses the M2/M3 pinned Python image
and CLI lifecycle, not a Docker SDK or an import from historical experiment code.
The default full-suite timeout is 5 seconds and the command/timeout are printed
before execution. The returned DockerTestResult includes status/reason,
command/timeout, bounded stdout/stderr, container exit code, validated report,
parent-outcome counts, truncation/cleanup flags, snapshot hash and elapsed time.

Before allocation, check the Docker server and the local image; never pull or
fall back to running workspace code on the host. Copy selected regular `.py`,
`.json` and `.txt` files with their directory structure into a temporary tree.
Exclude hidden paths, known dependency/build/output directories and conventional
credential filenames. Reject included symlinks/non-regular files and limit the
snapshot to 512 files/8 MiB. The original demo is non-sensitive; this allowlist is
not a detector for secrets embedded in otherwise permitted code/data. Other file
types require a later explicit extension. No imports/discovery run on the host.

Use network none, user 65534:65534, read-only root and source/test/collector
mounts, dropped capabilities, no-new-privileges, 128 MiB memory/no extra swap,
half a CPU and 16 processes, with the prior ulimits and clean env -i invocation.
Inspect the configuration before starting. Disable Docker's log driver to avoid
unbounded daemon log storage. A uniquely named disposable volume at /tmp holds
the separate report; there is no writable host mount. Named storage permits
deterministic cleanup even when create succeeds but its acknowledgement is lost.

Drain stdout/stderr concurrently with selectors, bounded to 64 KiB combined by
default. Timeout or output overflow stops the Docker CLI and always triggers
container removal; stopping the CLI alone does not stop the container. Individual
Docker management operations are bounded to 10 seconds and bounded output.
Read the report via docker cp's bounded tar stream (1 MiB report plus archive
overhead), accepting one regular report.json and never extracting archive paths
to the host. Remove the container and named volume in finally even on create
failure; if removal fails, confirm absence through a successful inventory call.
Unconfirmed cleanup overrides passed/failed as unverified/cleanup_failed while
retaining the preceding reason separately. Daemon loss can prevent cleanup; no
absolute removal guarantee or background cleanup service is claimed.

Validate exact schema-v1 fields and types, supported outcomes/issue shapes,
nonempty unique parent IDs, subtest parent relationships and outcome precedence.
Reject duplicate JSON keys, nonstandard constants, malformed UTF-8 and oversized
reports. Require exit status to match the collector's conservative policy and
normal, non-OOM container termination. Completed functional failures are failed;
missing/invalid reports, timeout, output overflow, no tests, skips/expected
failures, loading/incomplete results, engine/image/isolation errors and mismatched
exit status are unverified. Re-read selected workspace inputs after execution;
a changed manifest invalidates the result. This is a within-run check, not the
cross-repair orchestration. The reusable baseline and tools write guard are
implemented in step 4 below.

The report remains data from an untrusted Python process, not tamper-proof proof
of execution. Report volumes have no disk quota; output capture and disabled
logging bound host-side pipe/log accumulation, not all possible disk writes.
The implementation targets the project's POSIX macOS/Linux environment. Parallel
execution, dependency installation and configurable test commands remain out of
scope.

### Implemented scope: visible test protection (step 4)
Add a focused `harness/test_integrity.py` component, not a general authorization
system. FilePatch accepts a trusted keyword-only `protect_tests=False`, retaining
legacy default behavior. WorkspaceTools creates captured FilePatch objects with
protection enabled. Constructor/read validation remains unchanged, so existing
Python tests can be read normally. On apply and immediately before publication,
the enabled guard rejects the root tests tree and all spelling-case variants.
Existing canonical-relative-path, hidden-path, confinement, symlink, source-byte,
header, syntax, Preview and approval controls remain. The model cannot supply or
disable this constructor option. A protected edit returns tests_protected with
write_protection stage, without Git operations or approval. M1 whole-file and M2
default FilePatch/CLI diff paths are unchanged; no global Workspace write policy
is added.

`TestBaseline.capture(workspace)` returns a frozen dataclass containing sorted
immutable `(relative_path, SHA-256)` tuples. It covers all regular files in tests,
including __init__.py, helpers, nested tests and arbitrary binary/data fixtures.
Metadata timestamps are not identity. Generated __pycache__ directories and
regular .pyc files are excluded and never copied; cache-like directory names or
ordinary files named __pycache__ do not escape the manifest. Reject symlinks,
hidden entries and non-regular files without reading their contents. Bound the
manifest to 512 files/8 MiB. Only SHA-256 values and names are retained, not file
content. Its digest identifies the whole fixed manifest.

`baseline.verify(root)` compares a fresh inventory and byte hashes with that
same baseline. Changes, additions, deletions and renames fail as tests_changed;
it never accepts a new baseline or restores files. It can compare the workspace
and a temporary Docker input tree without tying the manifest to an absolute path.

run_demo_tests now accepts trusted optional `test_baseline`. When supplied it is
reused, not recaptured. When omitted, one baseline is captured for that single
invocation to retain the standalone API. Verify the original before Docker
preflight, both copy and original after snapshot creation, and both again after
execution before accepting the result. A mismatch returns unverified/tests_changed;
allocated resources still follow normal cleanup. Return tests_hash with the
result. Tests and fixtures are copied in full except the stated cache exclusions;
the source extension allowlist still applies outside tests. Fixed command and
discovery settings remain harness-owned and unchanged.

Step 5 implements loop-wide capture/reuse and integrity checks below, and step 6
adds automatic tests after tools-mode patches. Restoration and acceptance-test
exposure remain outside the current implementation. Default legacy
editing remains outside the tools-only guard by explicit student instruction.
Manifest checks are point-in-time evidence, not filesystem locks or protection
against malicious in-process test/report manipulation.

### Implemented scope: explicit native run_tests (step 5)
Expose read_file, apply_diff and run_tests in tools mode. run_tests requires a
JSON empty object: no command, paths, test selection, timeout, image, workspace or
baseline arguments are accepted. Update only the tools system prompt to describe
explicit testing; preserve the legacy generation interfaces and prompts.

The loop captures TestBaseline once before its first model request and passes
the same instance to WorkspaceTools and every Docker run. Missing/unsafe test
trees stop as test_baseline_error with zero model HTTP attempts and a controlled
baseline reason. Empty test trees can be captured but cannot verify a test run.
Check integrity before each model request/tool dispatch and at final return.
Detected changes block remaining actions, retain matching error results for the
original IDs in the current batch, and stop as test_integrity_error without
adopting a new baseline or requesting another model turn. Approved source edits
are retained. This section describes the explicit tool; step 6 adds post-apply
testing without changing its native argument/result contract.

WorkspaceTools delegates execution exclusively to run_demo_tests. It requires
the loop-supplied baseline; direct use without one returns unverified rather than
silently capturing another baseline. The result has an outer tool status plus
`tests` containing DockerTestResult fields: classification/reason, command,
timeout, report, stdout/stderr, exit status, counts, integrity and cleanup fields.
Outer success means a completed passed/failed test result; unverified uses outer
error plus a controlled reason code. A failed assertion is not an API error.
Expected runner exceptions become unverified/runner_error without leaking their
text or retrying. KeyboardInterrupt retains the existing interruption behavior.

Recursively redact configured keys and recognized credentials in test feedback
copies before returning them to the model/terminal. Do not modify original test
results, source reads or diff bytes. Append exactly one role=tool result with the
original tool_call_id. Explicit repeated requests execute again; no cache or
nested repair loop is added. Last-budget requests still run tests; results remain
local when no subsequent model request is permitted. Model calls remain counted
only at the existing HTTP gate.

The requested-tool observer announces the fixed command and timeout. The Docker
runner gains an announce=False presentation option for this caller; its default
standalone announcements remain unchanged. The result observer shows test
classification, counts, failed parent/subtest names/messages, suite issues and
exit code. Missing reports show unavailable counts rather than invented zeroes.
Printed diagnostic identifiers/messages use repr to escape control characters;
raw stdout/stderr remain available in the model result rather than being dumped
to the terminal. Observer test feedback is distinct from trace events.

Respan recognizes run_tests and retains the existing model/tool correlation and
timings. Its explicit event allowlist admits only test_status, nonnegative integer
counts for known outcomes and a bounded integer exit code. It does not receive
reports, output, names, diagnostics, paths or arbitrary tool dictionaries. New
baseline/integrity stop reasons are controlled error outcomes. No new export
request, logging system or automatic instrumentation is introduced. A tracing
failure never repeats tests or model calls. No live dashboard verification is
claimed for this step.

### Implemented scope: automatic verification and repair (step 6)
Keep FilePatch and the explicit native-tool interfaces focused on their existing
jobs. In run_tool_loop, a successful apply_diff records patch_applied immediately,
invalidates prior verification and invokes WorkspaceTools.run_tests once. That
method already delegates to the isolated runner with the original fixed baseline.
Attach its redacted tests payload to the same apply_diff result; retain the outer
success/path because publication happened even if tests failed or were unverified.
No extra native call ID, fake role=tool message or model request is introduced.
Cancelled/rejected patches do not run tests or invalidate an unchanged tested
version. There is no extra end-of-loop run. Explicit run_tests requests still
execute, even immediately after an automatic check; no cache is added.

Failed tests return useful feedback through normal conversation history. The
model can read the new version and propose another approved patch within the
same loop/call limit. Consumed read snapshots still require rereading; no nested
repair loop, automatic retries, test edits or rollback are introduced. Preserve
approved source bytes after test failure, infrastructure failure, API/protocol
failure, interruption or budget exhaustion. Automatic tests also run for an edit
requested on the last permitted model call. Those results may remain local when
no model request budget remains; do not claim the model received them.

ToolLoopResult now separates publication/cancellation, verification_status and
verification_reason, and stop_reason. Initially verification is unverified/not_run.
An applied edit becomes unverified/tests_not_completed before testing, so an
interruption cannot preserve an older pass or erase publication. Each explicit
or automatic test replaces verification with that run's classification. Passed
or failed results require a tested source fingerprint; missing identity is
unverified/missing_source_identity. At final return, workspace_matches reuses the
Docker runner's exact snapshot hashing rules without importing/executing workspace
code. A changed/unreadable selected source tree makes prior verification
unverified/workspace_changed_since_tests. Integrity failures override it as
unverified/tests_changed. This is point-in-time verification, not a filesystem
lock, proof of task completion or a claim that visible tests cover every behavior.

The CLI announces automatic testing after publication, prints the same command,
timeout and feedback as the explicit tool, and ends with distinct Patch applied,
Verification and Stop reason fields. Applied diffs display applied rather than
the ambiguous success label; completed explicit test tools display completed.
Raw protocol outer statuses remain unchanged. Model prose is not a success oracle:
model_finished can coexist with failed or unverified current code.

Respan marks the original apply_diff span with test_trigger=after_apply_diff and
only the existing controlled test status/counts/exit metadata. A small test_start
event marks entry so interruption retains an automatic/unverified marker; it does
not create a span or invent a tool-call ID. Existing span duration includes approval
and test time. The workflow root additionally receives verification_status from a
controlled final event. Workflow operation status and stop reason remain distinct
from test verification. No output, report, source, failure name/message or path
enters tracing. Tracing failure cannot repeat test or edit actions.

### Later work outside this implementation
- Extend the tools-mode test write guard to future create/delete/rename tools
  when those are authorized. The fixed baseline is already integrated in step 5.
- For M5, preserve sequential tool processing despite expected intermediate
  multi-file failures. For M7, use identical visible tests/policy and evaluate
  each final saved version. Keep acceptance tests outside the workspace,
  prompts and index until both runs finish; run them later in the same isolation.
- Use the recorded real unchanged-test repair for the final video; video delivery
  is still pending. Legacy whole-file/diff modes are deliberately preserved as
  historical modes; automatic verification belongs to tools mode.

## Rationale
Native callbacks avoid interpreting program output as a report. Separate parent
and subtest records prevent incorrect arithmetic and retain actionable failures.
Standard-library tooling and the existing loop/isolation minimize dependencies
and preserve understandable, bounded behavior as the demo grows.

## Consequences
The collector is synchronous and assumes standard sequential unittest execution.
It executes the supplied suite in-process; isolation belongs to the caller.
Reports contain diagnostic content and paths, so they are not safe telemetry.
Consumers must validate schema, completeness, source/test identity and exit status
and derive counts from records; complete alone never means verified.

Read-only files, hashes and a separate report channel prevent accidental changes
and output mixing, not malicious in-process monkey patching or report forgery.
No filesystem lock or tamper-proof test execution is claimed. Configurable skips,
parallel execution, durable logging, rollback and generic sandbox infrastructure
remain out of scope.

## Verification (2026-11-29)
Executed `python3 -B -m unittest discover -s tests -p test_test_runner.py -v`:
22 collector tests passed. Coverage includes native output/base result state,
success/failure/error, no tests, skips, expected failures/unexpected successes,
successful/multiple-failing/mixed/skipped subtests, repeated parent diagnostics,
class fixture errors/skips, real discovery import failure, early stop,
KeyboardInterrupt, stdout containing fake JSON, stale report rejection and the
standalone discovery entry point. Fixtures are authored tests, not generated demo
code, and require no service or Docker.

Executed `.venv/bin/python -B -m unittest discover -s tests -v`: all 277 harness
tests passed (255 existing plus 22 new). Existing network operations were mocked.
The new collector tests import only standard-library modules and the collector.
Full output: [harness-tests.txt](../experiments/milestone4/structured-results-2026-11-29/harness-tests.txt).

Executed the standalone collector in two isolated disposable containers using the
existing pinned image. The original factorial.py and unchanged demo tests were
copied into temporary directories. Only the mutant copy's factorial loop changed
from range(2, n + 1) to range(2, n), once; its independent verbose loop remained
unchanged. Both containers used:

```sh
python -I -B /collector/test_runner.py --start-directory /demo/tests --top-level-directory /demo --report /tmp/report.json
```

Reports confirm 30 passed/0 failed, complete=true, exit 0 on the original and
20 passed/10 failed, complete=true, exit 1 on the mutant. All 30 IDs are distinct;
subtests and suite_issues are empty in these demo runs. The normal unittest output
independently reports the same counts; stdout is empty. JSON was copied from its
dedicated file after exit, not parsed from terminal output.

The one-off verification used a disposable anonymous Docker volume at /tmp so
the non-root process could write its report without a writable host mount or
writable source/test files. Containers and anonymous volumes were removed.
Network none, non-root, read-only mounts/root, clean environment, capabilities,
resource limits and normal exit state were inspected. Suite timeout was 5 seconds;
the unchanged CLI tests retain their 2-second subprocess timeout. No image pull,
host execution of generated code or permanent Docker implementation was added.

Evidence: [verification and hashes](../experiments/milestone4/structured-results-2026-11-29/verification.txt),
[original JSON](../experiments/milestone4/structured-results-2026-11-29/baseline-report.json),
[mutant JSON](../experiments/milestone4/structured-results-2026-11-29/off-by-one-report.json),
[original human output](../experiments/milestone4/structured-results-2026-11-29/baseline-stderr.txt),
[mutant human output](../experiments/milestone4/structured-results-2026-11-29/off-by-one-stderr.txt)
and [exact mutation](../experiments/milestone4/structured-results-2026-11-29/mutation.diff).
Protected-file hashes confirmed that the original demo, demo tests and all other
harness modules remained unchanged. No .env read, API call, commit or push occurred.
M4 is not complete until later integration and required repair demonstrations
have been verified.

## Docker Runner Verification (2026-11-29)
25 new tests passed, covering bounded concurrent pipe capture, real timeout of an
authored host fixture, strict report/archive validation, Docker/image unavailable,
create timeout, partial output, output overflow, OOM/isolation errors, cleanup
failure, missing/invalid/empty reports, workspace changes and safe multi-file
snapshotting. Docker is mocked in these unit tests. The first run exposed a
macOS /var versus /private/var root-alias comparison issue; normalizing the root
resolved it. No original demo or demo test was executed on the host.

All 302 harness tests passed (277 previous plus 25 new). Nine actual Docker runs
through the new public function also matched expectations:

| Case | Result |
| --- | --- |
| Unchanged demo | passed; 30 passed, exit 0 |
| Temporary factorial off-by-one | failed; 20 passed/10 failed, exit 1 |
| Two authored source files plus unit tests | passed; 2 passed, exit 0 |
| Empty suite | unverified/no_tests, exit 2 |
| Controlled import failure | unverified/load_error, exit 2 |
| Sleeping test, 0.5-second suite limit | unverified/timeout |
| Output flood, 4096-byte output limit | unverified/output_limit; captured bytes bounded |
| Deliberately malformed report and early process exit | unverified/invalid_report despite exit 0 |
| Deliberately deleted report and early process exit | unverified/missing_report despite exit 0 |

The failure fixtures are authored controls, not AI output. Their source is saved
with the evidence. Protected hashes confirmed the original demo, its tests and
all pre-existing harness modules unchanged. Successful cleanup was reported for
every run, and subsequent Docker inventories found no matching container or
report volume. No image pull, .env read, model/tracing API request, commit or push
was performed. Evidence and source hashes:
[verification.txt](../experiments/milestone4/docker-runner-2026-11-29/verification.txt),
[live-summary.json](../experiments/milestone4/docker-runner-2026-11-29/live-summary.json),
[full regression log](../experiments/milestone4/docker-runner-2026-11-29/harness-tests.txt).

## Test Protection Verification (2026-11-29)
All 331 harness tests passed: 302 prior tests plus 25 new manifest/write-guard
tests and 4 new Docker integration unit tests. Coverage includes immutable
manifests, byte changes of the same length, additions/deletions/renames, renamed
fixture directories, binary fixtures, unchanged timestamps/source edits, caches
and cache-like names, copies, hidden files, symlinks, FIFO rejection, limits,
readable but non-editable tools tests, reserved case variants, model argument
override rejection, source editing/approval and legacy default behavior.
Docker unit tests also verify reuse of a supplied baseline without recapture,
corrupted-copy rejection before create, binary fixture copying and test changes
during execution overriding an otherwise passing report.

Actual Docker verification with the final components: the unchanged demo passed
all 30 tests using a fixed baseline, and an authored binary-fixture suite passed
its single test. Renaming that fixture's test file without changing its contents
was rejected against the same baseline as unverified/tests_changed before Docker
preflight. The only fixture mutation occurred in a separate temporary tree. All
containers/report volumes were removed. Protected hashes cover 95 files: the
original demo/tests, unchanged CLI/workspace/loop/collector and M1/M2 experiment
evidence. No historical evidence or original demo/test bytes changed.

Evidence: [verification.txt](../experiments/milestone4/test-protection-2026-11-29/verification.txt),
[regression log](../experiments/milestone4/test-protection-2026-11-29/harness-tests.txt),
[original demo result](../experiments/milestone4/test-protection-2026-11-29/baseline-result.json),
[binary fixture result](../experiments/milestone4/test-protection-2026-11-29/fixture-result.json),
[rename rejection](../experiments/milestone4/test-protection-2026-11-29/renamed-result.json).
No model/tracing API request, .env read, commit or push occurred. M4 and loop
integration remain incomplete.

## Native Test Tool Verification (2026-11-29)
20 new integration tests passed; all 351 harness tests passed (331 previous plus
20 new). All provider/Respan HTTP and Docker runner calls were mocked. No actual
Docker or network API request was made during this step. Tests cover strict empty
arguments (including decoded null), matching IDs and next-turn feedback,
passed/failed/unverified, before-model single baseline capture and identity reuse,
no-baseline failure, integrity drift blocking later batch actions, final-response
drift, last-call local results, no automatic tests after an approved patch,
runner exceptions, recursive key redaction without result mutation, CLI output
and unavailable counts, metadata-only tracing and tracing failure isolation.

Existing tools-mode test fixtures were given an empty tests directory to satisfy
the newly required baseline without executing generated code or changing demo
tests. Old unknown-tool tests now use delete_file instead of the newly supported
run_tests. Initial regression failures identified fixtures missing that directory;
the fixtures were corrected, not the baseline requirement weakened. Native-tool
definitions now intentionally contain three tools. Legacy M1/M2 tests and
protected source/evidence hashes remain unchanged.

A separately recorded local mock demonstration shows failed-test CLI feedback,
the exact role=tool result delivered on the next mocked model request, and the
content-free fake trace export. It is not live OpenRouter/Respan evidence.
See [verification.txt](../experiments/milestone4/native-run-tests-2026-11-29/verification.txt)
and [full regression log](../experiments/milestone4/native-run-tests-2026-11-29/harness-tests.txt).
No automatic post-apply tests, demo/test changes, .env read, commit or push were
performed. M4's automatic verification and real repair demonstration remain
pending.

## Automatic Repair Verification (2026-11-29)
20 new repair tests passed; all 371 harness tests passed (351 previous plus 20
new). Model and Respan HTTP and Docker runner operations were mocked throughout.
No actual Docker or API call occurred in this step. The reusable runner stubs
provide source fingerprints by hashing authored fixture bytes, not executing
generated code. Existing tools-loop regression fixtures now stub automatic runs;
the formerly no-auto assertion was updated to the explicitly approved behavior.

Verified two full sequences: automatic failure after an applied intermediate
edit -> reread -> separately approved repair -> automatic pass; and explicit
failure -> approved repair -> automatic pass. Tests check unchanged original test
bytes and baseline identity, matching original edit IDs, retained intermediate
source bytes, actual model count, approvals and no redundant final test run.

Additional cases cover final model prose claiming success despite failed tests,
latest failed edits replacing earlier passes, unverified Docker/timeout/report/
empty-suite/cleanup outcomes, rejected/cancelled patches, last-budget automatic
passed/failed/unverified results, interruption after publication, stale-read
rejection, changed/added sources invalidating an old pass, absent tested identity,
test integrity drift, two-source sequential intermediate failure, explicit testing
after automatic testing, tracing privacy/interruption and tracing export failure.
CLI mock fixtures were corrected to provide separate request and patch-approval
answers; production approval policy was not weakened.

Evidence includes a local CLI failure-repair-success demonstration, exact tool
feedback and fake trace metadata. These are mocked controls, not live model,
Docker or dashboard evidence. See
[verification.txt](../experiments/milestone4/automatic-repair-2026-11-29/verification.txt)
and [full regression log](../experiments/milestone4/automatic-repair-2026-11-29/harness-tests.txt).
Protected source/evidence hashes and an AST comparison confirm unchanged demo,
demo tests and legacy M1/M2 paths. No .env read, commit or push occurred. Required
live repair/video verification remains pending, so this does not close M4.

## Live repair and closure verification (2026-11-29)
This section supersedes the earlier steps' pending live-repair status. The student
ran the regular CLI with deepseek/deepseek-v3.2 and a six-call ceiling. The suite
initially reported 20 passed/10 failed. A proposal adding unreachable code after
return was cancelled without publication or automatic tests. A subsequent
one-line factorial upper-bound repair was approved and automatically verified:
30 passed/0 failed, exit 0. A final read preceded model_finished at 6/6 calls.
Both patch_applied and patch_cancelled are true for separate proposals;
verification_status is passed. The live run is not a demonstration of an applied
failing intermediate patch; that additional iterative case remains covered by
the mocked integration tests above.

Final source equals the original correct baseline and main demo byte for byte.
Test file paths and SHA-256 contents match baseline, experiment and main demo;
all 104 protected files match, including 88 M3 evidence files. The independent
closure Docker check passed all 30 tests with cleanup confirmed. Its initial
sandbox socket-access failure is retained separately as unverified, not omitted.
All 371 system tests passed again with real HTTP blocked, dotenv loading disabled,
and existing mocked provider/tracing/Docker operations. No implementation or
demo/test bytes changed during closure.

Two earlier Qwen failures are retained: call_limit after repeated failed suites
and an invalid_path read (actual argument unavailable), then api_error before
tools (exact API cause unavailable). Container-path ambiguity and duplicated
tracebacks are documented limitations, not new authorized implementation work.
These exploratory runs are not the controlled M7 comparison. Missing cost,
token, elapsed-time and balance measurements remain unavailable.

Successful trace: 0d6afa0206dd4ade9c6e3590622327ce. Terminal acknowledgement
confirms ingestion; no M4 dashboard observation is claimed. Raw logs remain local
and ignored; publication copies redact the absolute repository root and retain
original/publication hashes. See the
[M4 closure](../experiments/milestone4/README.md) for requirement mapping, logs,
integrity proof, isolated results, security audit and proposed Git paths.
M4 functionality is verified and prepared for closure; a working Git revision
still awaits explicit approval. Final video/submission remains pending. No model
or tracing API request, commit or push occurred during closure. Commit reference:
none (pending approval).
