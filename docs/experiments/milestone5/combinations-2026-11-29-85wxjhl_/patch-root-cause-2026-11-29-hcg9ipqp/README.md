# Focused patch root-cause investigation

Date: 2026-11-29. Scope: inspect the existing implementation and exercise
hand-authored patches only on disposable temporary copies. No harness, demo,
test, developer request or patch-engine source was changed. No real model or
Respan request was sent. The control implementation below is not an iCode
delivery and must not be promoted or counted as a successful live experiment.

## Conclusion
No read/serialization/patch-application defect was reproduced for the actual
baseline files. Correct patches apply through both FilePatch and native tools,
and the resulting temporary workspace passes all 44 visible tests in Docker.
Controlled context/whitespace/EOF mistakes produce the same category of Git
rejection observed in the live logs. This is consistent with model-generated
context being wrong, but the exact live cause is **undetermined** without the
original rejected patch arguments. Passing controls do not prove the absence
of every possible harness/provider defect.

## Live GPT-4.1 mini evidence
The original gpt41mini-terminal-5Golae log records 12/12 model attempts, two
git_check context failures at source hunk location 1, no Preview/publication,
and stop_reason=call_limit. It contains **no run_tests invocation**. The final
state is unverified/not_run, unlike DeepSeek's recorded 31/13 failed test result.
The final read_lines feedback was retained without a further model turn.

Trace a8955059f53244e9811b814a24aa3e04 is acknowledged in the terminal; no
dashboard/API observation was made here. Exact raw patch arguments and target
paths are unavailable. The existing CLI deliberately prints Preview only after
Git validation, and Respan excludes patch content. Neither trace ID can recover
the missing diff through the retained local evidence.

[live-run.json](live-run.json) records the source/request/log hashes and scope.
The original terminal log is untouched. A path-redacted publication copy is
saved alongside this report; the user's pasted attachment is preserved under
the private, ignored, mode-700 directory with mode-600 file permissions. The
original terminal request matches the frozen request exactly; whitespace typos
in the pasted attachment are not present in that original log.

## Exact read representation
The native WorkspaceTools.read_file does **not** use Workspace.read_file's
read_text helper. It creates FilePatch and decodes that instance's captured
read_bytes result as UTF-8. There is no strip, line numbering, newline conversion
or code fence. The same FilePatch instance remains the edit snapshot.

Both real source results round-trip to byte-identical input, with identical
SHA-256 and ends_with_newline=false. Controlled empty, LF, no-final-LF and Unicode
CRLF files also round-trip exactly. See [read-controls.json](read-controls.json).

The loop puts the result dictionary in tool-message content using json.dumps.
The code therefore appears as a JSON string with escaped quotes/newlines, not
as a preformatted source block. The outer HTTP request adds the normal outer
JSON encoding layer. This is expected representation, not evidence of lost or
duplicated source characters. In the mocked real loop/client test, preparing
the request with requests.Request.prepare and decoding both layers recovered
the exact original source bytes and EOF flags. See
[wire-boundary.json](wire-boundary.json), including a bounded repr of the inner
tool-result JSON and exact source hashes.

This checks the actual local code path at a mocked HTTP boundary; it does not
claim to observe how the provider or model interpreted the earlier live payload.
The readable JSON escapes may be a model interpretation challenge, but no
transport corruption was demonstrated.

## Diff path to Git
The client preserves the raw function-argument string. The loop JSON-decodes it
once and dispatches path/diff to the existing native method. Nonempty validation
does not strip or rewrite the diff. The only permitted normalization appends one
terminal LF to a recognized hunk line when needed; it does not synthesize context
or EOF markers. All probe inputs sent to subprocess.run matched either the
original diff or exactly that single-LF variant.

FilePatch checks headers/path/test protection/source version, writes the captured
original bytes to a temporary candidate and invokes:

```text
git apply -p1 --recount --check
git apply -p1 --recount
```

Both calls receive the same processed string through input=..., text=True.
The observed Python process encoding is UTF-8. The probes recorded each Git
argument list, input SHA-256 and return code while delegating to real Git.
The candidate bytes before each Git call equaled the original snapshot. After
syntax validation and simulated approval in the disposable fixtures, the
published result exactly matched the authored expected bytes.

The full mocked-provider loop also applied both patches using the ordinary
read_file/apply_diff/history/client flow. Its automatic Docker results were
explicitly stubbed as unverified to avoid repeated test execution; the real
44-test Docker verification was a separate, recorded step. No live model
answered any request in these probes.

## Whitespace, context and EOF controls
[source-byte-facts.json](source-byte-facts.json) records the actual source facts:
calculator.py has 18 lines, trailing spaces on otherwise blank docstring lines
8 and 11, and no final LF. factorial.py has 44 lines, no CR bytes or trailing
spaces, and no final LF. read_file preserves these differences.

Fifteen real-Git patch controls completed, with ten accepted patches and five
expected rejections; every assertion passed. Full details are in
[patch-controls.json](patch-controls.json).

| Control | Observed result |
| --- | --- |
| Correct calculator and CLI diffs via both FilePatch and native apply_diff | Four successful, byte-exact edits |
| Whole-file context with original blank-line spaces and EOF markers | Successful edits |
| Remove EOF markers from a hunk touching the unterminated final line | Rejected at git_check |
| Remove existing spaces from blank context lines | Rejected at git_check, hunk location 1 |
| Substitute a different first context line | Rejected at git_check, hunk location 1 |
| Copy literal JSON backslash-quote escapes into source context | Rejected at git_check, hunk location 1 |
| Wrong hunk line counts with unchanged body | Accepted with existing --recount |
| Omit terminal LF after a normal context line | Direct FilePatch rejects; native single-LF normalization succeeds |
| Omit terminal LF after a complete EOF-marker line | Git accepts it directly; native normalization also succeeds |

The first probe draft assumed Git rejected every missing diff-terminal LF. The
EOF-marker control disproved that assumption; its expectation was corrected,
and a separate ordinary-context-line control demonstrates the actual rejection.
No production logic changed to satisfy the probe.

The two [manual math](manual-valid-calculator.py.diff) and
[manual CLI](manual-valid-factorial.py.diff) patches were authored solely as
controls. The math patch explicitly handles EOF. The short CLI patch does not
touch the final source line and therefore needs no EOF marker, while preserving
that file's lack of a terminal LF. The broader CLI control includes the last
line and its required marker. Missing source EOF markers and a missing terminal
LF on the diff document are different issues.

These synthetic failures demonstrate mechanisms, not the exact live patches.
The sanitized source line number alone is not the offending character, patch
target or proof that whitespace/EOF was the cause of either model's failure.

## Functional check in isolation
[temporary-control-docker-result.json](temporary-control-docker-result.json):
**44 passed, exit 0, cleanup_ok=true** on the disposable patched copy. The copied
tests were byte-identical to the frozen 44-test baseline. The existing runner
used its pinned cached image, no network/secrets, non-root process, read-only
inputs/root, bounded resources/output and unchanged five-second timeout.
No generated or fixture demo code was imported/executed on the host.

The real experiment workspace and main demo remain untouched; the actual
combinations feature is still absent there. The temporary controls do not
replace the failed model outcomes. The repository's preexisting protected
hashes, source/test/request hashes and original logs are checked after cleanup.

## One recommended next step: capture the next raw rejected diff locally
Use a narrowly scoped experiment-only capture wrapper, following the existing
M3 capture pattern but targeting this workspace and both approved source paths.
The old M3 launcher cannot be reused unchanged: it is fixed to its old workspace,
baseline hash, one source, model and four-call ceiling.

Before delegating an apply_diff call, the wrapper should save the **exact decoded
diff string as UTF-8 before normalization**, the matching FilePatch original
source snapshot, relative target and hashes. Also record whether normalization
adds its one LF, and the final stage plus local Git stderr. A sequence number
is sufficient to match attempts; retaining the tool-call ID at dispatch is
useful if that boundary is wrapped. Save neither credentials nor full request
headers/history. Invoke the original method once with unchanged arguments and
return its original result; capture failure must not repair/retry an edit.

Store unmodified diagnostic bytes under a unique mode-700 folder outside the
model workspace, with mode-600 files and Git exclusion. Any publication copy
must be redacted separately so exact local capture is not confused with a
filtered copy. Nothing should be added to Respan or the model prompt. Raw diff
plus captured source enables deterministic replay without another model call.

This is a proposal only: no capture wrapper or editing-engine change was
implemented and no new live run was started. Changing source formatting or
relaxing Git validation before obtaining that evidence is not warranted by
these results.

## Reproduction boundary
The [probe.py](probe.py) script creates new disposable /tmp fixture copies and
uses fake HTTP responses, real Git and simulated approvals only for those
copies. It must not be pointed at the actual workspace. From the repository root:

```sh
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B docs/experiments/milestone5/combinations-2026-11-29-85wxjhl_/patch-root-cause-2026-11-29-hcg9ipqp/probe.py
```

The script's retained temporary path is for the separate isolated Docker check
and later cleanup; the current investigation cleaned its own temporary source
copies after recording results. Re-running the script creates a new such copy.
No new repository test file, production code change, API call, commit or push
was performed by this investigation.
