# Failed live repair: targeted diagnosis

Date: 2026-11-29. Trace: `6ca761824ecf4fc28d8d910d457bb231`.

## Observed outcome
The terminal records six model calls and this tool sequence: run_tests,
read_file, run_tests, run_tests, run_tests, run_tests. Each of the five suite
runs reports 20 passed/10 failed and exit 1. read_file returns invalid_path.
No apply_diff request appears. The run stops at call_limit with no edit and
Verification: failed. The final test result was retained locally at the limit.
Trace ingestion was reported accepted; the dashboard was not accessed.

## Path rejection: evidence and limits
The terminal omits the requested path and error message. Respan intentionally
records no tool arguments. The exact rejection reason cannot be recovered from
these artifacts. The current tools return invalid_path for both noncanonical
or absolute paths and disallowed or nonexistent Python targets.

Offline read-only probes on the actual experiment workspace succeeded for
factorial.py and tests/test_factorial.py. /demo/factorial.py, ./factorial.py and
demo_workspace/factorial.py were rejected. These are candidate demonstrations,
not a reconstruction of the live argument. No defect preventing a valid read
has been reproduced; attributing the rejection definitively to the model or
harness would exceed the evidence.

## Feedback weaknesses
The model receives container paths in the command and exception tracebacks,
although read_file requires paths relative to the selected workspace. Container
paths are not explicitly labelled as a different namespace. Error messages are
generic, and the terminal shows only the error code.

The saved preflight result has 10,057 stderr characters and ten tracebacks;
the structured report repeats those ten tracebacks. Both contain /demo/ paths.
A tool response constructed from that result is 23,695 JSON characters. This
measures a preflight proxy, not the missing live payload or its token count.
Full tool responses accumulate in model history; repeated unchanged tests add
redundant context. The final execution's feedback was not sent to another call.
These are plausible usability problems, not evidence of the cause of this run.
Outer tool success denotes a completed run; nested tests.status remains failed.

Repeated suite executions were explicit model requests, not automatic post-edit
verification. No edit occurred. The harness respected the call ceiling and did
not report success. This demonstrates failure to progress after a read error,
but does not establish a particular internal reasoning failure or context limit.

## Shortest next step
Use the same model and six-call ceiling with a separate terminal log. Preserve
this failed attempt. Add one procedural instruction to the original request:

> After the first test run, call read_file with {"path":"factorial.py"} before requesting any more tests.

The filename was already in the original request. This does not reveal the
algorithmic repair. Preserve test immutability, manual patch approval and the
automatic full-suite check after an accepted edit. A successful demonstration
still requires an applied repair and 30 passed/0 failed on that version.

If this controlled retry fails at the same point, consider an independently
approved small diagnostics change (workspace-relative guidance and safe local
path-error details). Do not weaken path protections or assume a larger call
budget fixes the cause. No code change is implemented by this analysis.

## Preservation and checks
All 104 protected file hashes match, including main demo, harness and M3 evidence.
The seeded experiment source is unchanged and tests match the fixed baseline.
The raw terminal log is untouched; its SHA-256 and structured findings are in
failure-analysis-0qVM6g.json. Prepared experiment.json/README.md remain historical
preparation records; this analysis records the subsequent failed user run.
Only these analysis documents were added. No API calls, Docker runs, source/test
edits, commit or push were performed. Astra provided an independent read-only
review and concurred with the uncertainty and prompt-only next step.
