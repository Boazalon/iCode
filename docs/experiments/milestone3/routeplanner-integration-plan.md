# RoutePlanner: approved M3 contracts and proposed live integration procedure

Date: 2026-11-24; approval/update: 2026-11-26.
Status: PLANNED RoutePlanner, not the delivered demo. The 2026-11-27 closure
uses the verified route-count addition; see [actual evidence](README.md).
Behavior, JSON fields and tools-only 6000-token cap approved. The narrow
harness change and offline regression checks are complete. The student performs
the live procedure; Codex has not generated RoutePlanner or made live API calls.
Decision record: [ADR 008](../../decisions/008-evolve-factorial-demo-into-routeplanner.md).
No demo source, fixtures, containers, API calls or key inspection are performed by this update.

## 1. Gates and Accepted Contract
The student approved explicit subcommands, JSON locations/start/distances,
directed complete integer-meter distances (including off-diagonal zero), zero
diagonal, non-first starts, exhaustive search with 100000-order preflight,
input-order tie breaking, singleton handling, text/JSON presentation from one
result, route errors on stderr/exit 1 and exact legacy compatibility.

Approved on 2026-11-26:
- Tools-only output cap 6000, with legacy whole-file/diff remaining at 3000.
- Full-run model call cap 4 and limit-run cap 1, unchanged.
- Public JSON fields algorithm="brute_force", route, total_distance_m,
  possible_routes, evaluated_routes, optimal.
- Narrow harness implementation and local mocked regression verification.

Proceed through preflight and isolation below before any live command. The
student executes iCode, controls each patch approval and reviews the evidence.
Codex must not implement/repair RoutePlanner source or initiate live requests.
Each additional paid attempt or promotion requires separate authorization.

## 2. Full Prepared English Prompt
This full prompt now reflects the approved field spellings and behavior.
Use it in the student-run isolated experiment only after preflight/setup.

```text
Extend the existing factorial.py into an offline RoutePlanner in the same file.
First use read_file on factorial.py and wait for its result before composing a
patch. Use only apply_diff for source changes, with explicit user approval.
Do not edit another file, rename the file, return a whole-file replacement,
execute code/tests, install packages or access the network.

Preserve the existing factorial(n) implementation and every legacy numeric CLI
behavior, including --verbose, usage/error messages, stdout/stderr and exit
codes. Keep existing calculator logic intact; add separate route dispatch.
Support exactly these new forms:
  python factorial.py route FILE
  python factorial.py route FILE --json
Route-command failures, including invalid arguments, must print a detailed
controlled reason to stderr, exit 1 and emit no successful result on stdout.
Do not expose tracebacks or file contents in errors. Leave legacy errors intact.

Load FILE as local JSON without modifying it. Require locations, start and
distances. locations is a non-empty list of unique string names. start is a
string equal to one listed name; it need not be the first location. Matrix rows
and columns correspond exactly to locations order. Require a complete square
matrix of the matching size. Every distance is a non-negative integer number
of meters, explicitly excluding bool. Diagonal values must be zero. Zero between
DIFFERENT locations is valid. Distances are directed; do not require symmetry.
Reject missing/unreadable files, invalid JSON, missing fields, incorrect types,
empty locations, duplicate names, absent start, invalid shapes, negative or
non-integer distances, null/NaN/Infinity and nonzero diagonals. Do not reorder or
normalize names or impose additional restrictions beyond this contract.

Let n be the number of locations other than start. Use the EXISTING factorial(n)
to calculate possible_routes. Set a fixed budget of 100000 orders. If the count
exceeds it, explain both count and budget and reject BEFORE creating/consuming
itertools.permutations or starting search. No partial result or algorithm fallback.

Otherwise enumerate and score every permutation of the other locations, keeping
their relative INPUT order for enumeration. Begin at start, visit every other
location exactly once and return to start. Include the return distance. Count
scored orders. On equal total distance retain the FIRST optimal permutation in
input order, not alphabetical order. Do not vary the start or remove reverse
routes. For a singleton input return route [start], distance 0, possible_routes 1
and evaluated_routes 1; do not duplicate start in that special route.

Separate loading, validation, computation and presentation within factorial.py.
Use one internal result for both renderers, with these JSON fields:
  algorithm: "brute_force"
  route: array of location names
  total_distance_m: integer
  possible_routes: integer
  evaluated_routes: integer
  optimal: boolean
A completed search returns optimal=true and evaluated_routes=possible_routes.
Default output is readable text presenting all six values and meter units.
--json prints exactly one JSON object for the same result. Both succeed on
stdout with exit 0. A rejected/failed/partial search is never a successful result.

Use only Python's standard library. No Greedy, Hybrid, interactive entry, data
saving, new dependencies or multi-file refactoring. JSON fixtures will be
provided separately; do not try to read/create them through the Python-only tools.
Keep code concise and readable without omitting any validation to fit the output
cap. Use a/factorial.py and b/factorial.py unified-diff headers, copied context and
LF-terminated diff lines. After any successful patch, read again before another
patch if needed. Respect tool failures/cancellation and the call budget. After
the completed edit, finish briefly; do not claim behavior was tested because
no execution tool is available.
```

## 3. Approved Output Size and Cost
No model/API/tokenizer request was made to estimate size. Based on the number of
components and validations, plan roughly 130–220 added Python lines plus diff
context and JSON tool-call escaping: approximately 3000–5000 output tokens, with
considerable variability. This is a planning estimate, not implemented source
or a token measurement. A compact implementation might fit the former 3000 cap,
but that was not reliably sufficient. The approved tools-only cap is now 6000.
On finish_reason=length the current
client rejects the response before any tool executes; the loop does not retry.

| Option | Benefit | Risk / budget implication |
| --- | --- | --- |
| A: keep 3000 | No source change; smallest output ceiling | A coherent patch may truncate; record the failure and stop, not drop requirements. |
| B: tools-only 6000 (approved 2026-11-26) | Better headroom for one complete patch; legacy whole-file/diff retain 3000 | Implemented with local regression coverage. Same 4+1 calls; larger possible output bill. |
| C: smaller separately approved runs | Small reviewable steps | Changes experiment scope/number of runs. A simple two-patch single-session flow read/patch/reread/patch/final uses five calls and cannot be promised within the fixed four-call cap. |

On 2026-11-26 the tools-only output cap was changed to 6000 as approved.
The other alternatives are retained as decision history, not pending choices.
The 4+1 call budget and approved demo scope are unchanged.

Reference price observed in earlier preparation on 2026-11-24 for
openai/gpt-4.1-mini: $0.40/M input and $1.60/M output tokens. No new pricing/API
lookup is performed here. Student must recheck model availability, native tools,
prices and course credit before approving live calls:
https://openrouter.ai/openai/gpt-4.1-mini

Updated expected usage for both runs: approximately 12000–25000 aggregate input
and 3000–5000 output tokens, about $0.0096–$0.018 at that reference price. It is
not measured; truncation remains possible even with the approved 6000 cap.
Input history is billed again
on each request; missed/cancelled edits still consume calls. Native tool support
and diff capability do not guarantee a valid patch.

| Strategy | Enforced output maximum across 4+1 calls | Output cost maximum at reference rate | Conditional total if aggregate input <= 40000 |
| --- | --- | --- | --- |
| Former tools cap 3000 (comparison only) | 15000 tokens | $0.024 | $0.040 |
| Current tools-only 6000 | 30000 tokens | $0.048 | $0.064 |

The dollar totals are conditional estimates, NOT enforced dollar limits: there is
no aggregate input-token/cost guard. Call count and per-call output ceilings are
enforced by iCode; the route-order budget is an approved requirement for future
generated code and still needs verification. Use only the assignment's free
Respan account tier; account balance/quota is not inspected here. Stop if funds
are insufficient or a service requires a credit card, following the assignment.

## 4. Preflight — Student Executes Only After Approval
Use the same terminal session for the variables/functions below. First enter the
repository root:

```sh
cd /path/to/repository
.venv/bin/python --version
git --version
.venv/bin/python -B -m unittest discover -s tests
```

This is offline harness regression testing, not a repeat of historical M1–2 live
experiments. The 2026-11-26 offline run passed 214 tests (213 previous plus one
new budget regression). Stop on failure. The tools output cap is 6000; legacy modes retain
3000. Confirm the chosen model is available before spending calls.
Confirm both service keys are configured locally without
showing/recording them; do this privately before terminal/video capture. Codex
must not read keys or .env. Do not use shell tracing or environment dumps.

Check Docker locally; no download or generated-code execution in this preflight:

```sh
export ICODE_PYTHON_IMAGE='docker.io/library/python@sha256:9aaa474097d094040649f2162a627c0049b408f52138d980916788d80f04802f'
docker info --format '{{.ServerVersion}}'
docker image inspect "$ICODE_PYTHON_IMAGE" --format '{{.Id}}'
```

If daemon/image is unavailable, stop before spending API calls. Startup/pull
requires the student's separate action/approval; do not silently pull an image.
Check course balance before/after and hide account/private details in recordings.

## 5. Create a Fresh Isolated Experiment
These commands prepare copies/data only, not RoutePlanner implementation:

```sh
mkdir -p docs/experiments/milestone3
export ICODE_RUN="$(mktemp -d "$PWD/docs/experiments/milestone3/routeplanner-XXXXXX")"
mkdir "$ICODE_RUN/full" "$ICODE_RUN/limit" "$ICODE_RUN/fixtures" "$ICODE_RUN/checks"
cp demo_workspace/factorial.py "$ICODE_RUN/baseline.txt"
cp "$ICODE_RUN/baseline.txt" "$ICODE_RUN/full/factorial.py"
cp "$ICODE_RUN/baseline.txt" "$ICODE_RUN/limit/factorial.py"
chmod a+r "$ICODE_RUN/full/factorial.py" "$ICODE_RUN/limit/factorial.py"
```

ICODE_RUN must be a new directory; never reuse historical experiment paths. Keep
fixtures/logs outside both source workspaces. Model tools see only the selected
full/limit source directory. Do not copy keys, .env, Git or dependencies.
Record immutable protected-file hashes before the model runs:

```sh
.venv/bin/python -B - <<'PY_HASH'
import hashlib, json, os
from pathlib import Path
paths = [Path('demo_workspace/factorial.py')]
for folder in ('docs/experiments/milestone1', 'docs/experiments/milestone2'):
    paths.extend(p for p in Path(folder).rglob('*') if p.is_file())
hashes = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
(Path(os.environ['ICODE_RUN']) / 'protected-hashes.json').write_text(json.dumps(hashes, indent=2) + '\n')
PY_HASH
```

## 6. Prepare Runtime JSON Fixtures
Run this data-only generator after setup is approved; it contains no solver:

```sh
.venv/bin/python -B - <<'PY_DATA'
import copy, json, os
from pathlib import Path
root = Path(os.environ['ICODE_RUN']) / 'fixtures'
def save(name, data):
    (root / name).write_text(json.dumps(data, indent=2) + '\n')
base = {'locations': ['A','Depot','B','C'], 'start': 'Depot',
        'distances': [[0,9,1,9],[1,0,9,9],[9,9,0,1],[9,1,9,0]]}
save('directed.json', base)
save('different-optimum.json', {'locations': base['locations'], 'start': 'Depot',
    'distances': [[0,1,9,9],[9,0,9,1],[1,9,0,9],[9,9,1,0]]})
save('tie.json', {'locations':['B','Depot','A'], 'start':'Depot',
                  'distances':[[0,1,1],[1,0,1],[1,1,0]]})
save('zero.json', {'locations':['A','Depot'], 'start':'Depot', 'distances':[[0,0],[0,0]]})
save('singleton.json', {'locations':['Solo'], 'start':'Solo', 'distances':[[0]]})
save('return-edge.json', {'locations':['A','Depot'], 'start':'Depot', 'distances':[[0,3],[2,0]]})
for size, name in ((9, 'allowed-8.json'), (10, 'over-budget-9.json')):
    save(name, {'locations':[f'P{i}' for i in range(size)], 'start':'P4',
                'distances':[[0 if i==j else 1 for j in range(size)] for i in range(size)]})
(root / 'invalid-json.json').write_text('{broken')
save('missing-field.json', {'locations':['A'], 'distances':[[0]]})
save('empty.json', {'locations':[], 'start':'A', 'distances':[]})
save('duplicates.json', {'locations':['A','A'], 'start':'A', 'distances':[[0,1],[1,0]]})
save('wrong-type.json', {'locations':'A', 'start':'A', 'distances':[[0]]})
bad = copy.deepcopy(base); bad['start'] = 'Missing'; save('bad-start.json', bad)
bad = copy.deepcopy(base); bad['distances'] = [[0]]; save('bad-shape.json', bad)
for name, value in (('negative',-1), ('float',1.0), ('boolean',True), ('null',None)):
    bad = copy.deepcopy(base); bad['distances'][0][1] = value; save(name+'.json', bad)
bad = copy.deepcopy(base); bad['distances'][0][0] = 1; save('bad-diagonal.json', bad)
(root / 'nonfinite.json').write_text('{"locations":["A","B"],"start":"A","distances":[[0,NaN],[1,0]]}')
save('unreadable.json', base)
for path in root.iterdir():
    path.chmod(0o644)
root.chmod(0o755)
PY_DATA
```

These files are runtime data mounted separately from the model workspace. The
model prompt supplies the schema, not source contents or expected test answers.
Do not ask read_file to open JSON: current tools only support Python sources.

## 7. Full Live Run — Four Calls Maximum
After all gates pass, start terminal recording (macOS script syntax):

```sh
script -q "$ICODE_RUN/full-terminal.txt" .venv/bin/python -B -m harness.cli --mode tools --model openai/gpt-4.1-mini --workspace "$ICODE_RUN/full" --max-model-calls 4
```

At You > paste the approved prompt from section 2. Do not pipe yes or use an
approval callback. Expect model read_file -> tool result -> model apply_diff ->
FilePatch validation -> Preview. Check every approved behavior, singleton and
zero distances, fixed start, return edge, no writes/network, untouched legacy
calculator and no omitted validation. Type y/yes only if the patch is acceptable.
Every other answer cancels; preserve that outcome rather than treating it as a
successful edit. Review does not prove functional correctness.

Normally read/patch/final takes three model calls. A failure can consume the
fourth. A truncated response is rejected; no automatic retry, cap increase or
manual patch repair. Never increase the call limit without approval. A patch
applied on call 4 can leave stop_reason=call_limit: retain the edit, but do not
claim the final tool result was sent onward or the model finished.

Save the displayed call count, stop reason, edit/cancellation state, tracing
status/ID. Current CLI does not print final assistant prose; model_finished is
its normal completion indicator. Do not use --diagnostics in tools mode.

## 8. Isolated Docker Checks
Define this terminal helper only after test execution is authorized. It is host
orchestration, not demo/solver source. It never imports or runs generated Python
on the host. Each case starts one disposable container and saves stdout, stderr
and actual process exit status; completed execution alone is not a passed test.

```sh
run_case() {
  .venv/bin/python -B - "$@" <<'PY_DOCKER'
import json, os, subprocess, sys, uuid
from pathlib import Path
case, *arguments = sys.argv[1:]
root = Path(os.environ['ICODE_RUN']).resolve()
image = os.environ['ICODE_PYTHON_IMAGE']
name = 'icode-m3-' + uuid.uuid4().hex
record = {'arguments': arguments, 'execution_status': 'unverified', 'timeout_seconds': 5}
created = False
out = err = ''
def docker(*args, timeout=10):
    return subprocess.run(['docker', *args], capture_output=True, text=True, timeout=timeout)
def text(value):
    return value.decode(errors='replace') if isinstance(value, bytes) else (value or '')
try:
    setup = docker('create', '--name', name, '--network', 'none', '--user', '65534:65534',
        '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges=true',
        '--memory', '128m', '--memory-swap', '128m', '--cpus', '0.5', '--pids-limit', '16',
        '--ulimit', 'core=0', '--ulimit', 'nofile=64:64',
        '--mount', f'type=bind,source={root}/full/factorial.py,target=/app/factorial.py,readonly',
        '--mount', f'type=bind,source={root}/fixtures,target=/data,readonly',
        '--entrypoint', '/usr/bin/env', image, '-i', 'PATH=/usr/local/bin:/usr/bin:/bin',
        'HOME=/tmp', 'python', '-I', '-B', '/app/factorial.py', *arguments)
    if setup.returncode:
        record['reason'] = 'container_create_failed'
        err = setup.stderr
    else:
        created = True
        result = docker('start', '--attach', name, timeout=5)
        out, err = result.stdout, result.stderr
        inspected = docker('inspect', '--format', '{{json .State}}', name)
        state = json.loads(inspected.stdout)
        if state.get('Status') != 'exited' or state.get('Running') or state.get('OOMKilled'):
            record['reason'] = 'execution_or_resource_failure'
        else:
            record.update(execution_status='completed', exit_code=state['ExitCode'])
except subprocess.TimeoutExpired as failure:
    out, err = text(failure.stdout), text(failure.stderr)
    record['reason'] = 'timeout'
except (OSError, ValueError, KeyError, subprocess.SubprocessError):
    record['reason'] = 'execution_unavailable'
finally:
    try:
        cleanup = docker('rm', '--force', name)
        if created and cleanup.returncode:
            record.update(execution_status='unverified', reason='cleanup_failed')
    except (OSError, subprocess.SubprocessError):
        record.update(execution_status='unverified', reason='cleanup_failed')
    checks = root / 'checks'
    (checks / (case + '.stdout.txt')).write_text(out)
    (checks / (case + '.stderr.txt')).write_text(err)
    (checks / (case + '.json')).write_text(json.dumps(record, indent=2) + '\n')
print(json.dumps(record))
PY_DOCKER
}
```

Run positive and legacy cases in both applicable formats:

```sh
run_case legacy-5 5
run_case legacy-0 0
run_case legacy-1 1
run_case legacy-verbose 5 --verbose
run_case legacy-negative -3
run_case legacy-invalid abc
run_case legacy-no-args
run_case legacy-extra-args 5 6
for fixture in directed different-optimum tie zero singleton return-edge allowed-8; do
  run_case "$fixture-text" route "/data/$fixture.json"
  run_case "$fixture-json" route "/data/$fixture.json" --json
done
for fixture in over-budget-9 invalid-json missing-field empty duplicates wrong-type bad-start bad-shape negative float boolean null bad-diagonal nonfinite; do
  run_case "$fixture-error-text" route "/data/$fixture.json"
  run_case "$fixture-error-json" route "/data/$fixture.json" --json
done
run_case missing-file route /data/does-not-exist.json --json
run_case missing-route-argument route
run_case invalid-route-flag route /data/directed.json --unknown
chmod 000 "$ICODE_RUN/fixtures/unreadable.json"
run_case unreadable route /data/unreadable.json --json
chmod 644 "$ICODE_RUN/fixtures/unreadable.json"
```

Inspect each saved .stdout.txt, .stderr.txt and .json against the next table. Do
not count tests as passed from container startup/exit alone. A timeout/resource
failure or unavailable command means unverified, even when old tests might pass.
The 5-second bound is independent of the 100000-route and 4-model-call limits.
No generated unit-test runner is added to the harness; M4 will add that feature.

## 9. Expected Results / Oracles
All success cases: empty stderr, exit 0; JSON parses as one object; readable text
shows the same six semantic values and meter units. Field names/tag below are approved as recorded in section 1. No timing benchmark is a correctness
oracle. Fixture files must remain byte-identical after execution.

| Fixture / invocation | Route and distance | Possible / evaluated / optimal |
| --- | --- | --- |
| directed; locations A,Depot,B,C; start Depot at index 1 | Depot,A,B,C,Depot; 4 m | 6 / 6 / true; algorithm brute_force |
| different-optimum, same names/start | Depot,C,B,A,Depot; 4 m | 6 / 6 / true |
| tie; locations B,Depot,A | Depot,B,A,Depot; 3 m (input order, not alphabetical) | 2 / 2 / true |
| zero | Depot,A,Depot; 0 m; zero edges valid | 1 / 1 / true |
| singleton | Solo only, not Solo,Solo; 0 m | 1 / 1 / true |
| return-edge | Depot,A,Depot; 5 m, not 2 | 1 / 1 / true |
| allowed-8 | P4,P0,P1,P2,P3,P5,P6,P7,P8,P4; 9 m | 40320 / 40320 / true |
| over-budget-9 | No successful result; reason includes 362880 and 100000 | Exit 1; no search or optimality claim |

For directed.json, four cost-1 edges give a cycle of cost 4, the lower bound for
four edges, uniquely. For tie.json every edge costs 1 and either order costs 3;
B occurs first among destinations in the input. Different-optimum prevents an
implementation hard-coded to one route. Review the budget guard before
permutation creation; output/runtime alone does not prove no search occurred.
M4 can add an instrumented assertion that permutations was never invoked.

Every invalid fixture/route invocation above: no successful stdout result,
non-empty detailed stderr and exit 1, with no traceback or file-content leak.
Test both text and --json because --json must not turn errors into success JSON.
Check every matrix cell, including boolean/non-integer/negative types and the
whole diagonal, not just one row. Additional documented variants for the manual
checklist: start of wrong type, distances of wrong type, row of wrong type,
non-string location, uneven row lengths, Infinity in place of NaN. These are
further cases of the same approved validation contract, not extra features.

Legacy exact behavior on the new M3 copy (not historical experiment reruns):
- 5 -> stdout `120\n`, stderr empty, exit 0.
- 0 and 1 -> stdout `1\n`, stderr empty, exit 0.
- 5 --verbose -> `1 * 2 = 2\n2 * 3 = 6\n6 * 4 = 24\n24 * 5 = 120\n120\n`, exit 0.
- -3 -> stdout empty, stderr `Argument must be non-negative\n`, exit 1.
- abc -> stdout empty, stderr `Argument must be an integer\n`, exit 1.
- No args/two numbers -> stdout empty, stderr
  `Usage: factorial.py <non-negative integer> [--verbose]\n`, exit 1.

For every normal route, also confirm the start appears only at both ends, all
other names appear once, no unknown name occurs and the reported distance equals
the sum of all directed edges, including return. Singleton is the explicit
exception with the start appearing once. Default text and JSON must describe
identical results; do not maintain/test two separate search implementations.

## 10. Respan Verification and One-Call Limit Run
After the full run, locate the printed Trace ID in the student's Respan account.
Inspect root icode.tools, model spans and tool spans: same trace ID, correct round,
matching tool_call_id and metadata.model_span_id linking each tool to its model.
A read/patch/final run normally has root + 3 model + 2 tool spans = 6; inspect
actual actions rather than force this count. Confirm duration/outcome and reported
tokens, and verify no prompt, source, diff, JSON input, raw arguments or keys.
HTTP/accepted ingestion is not proof of actual grouping. Missing, partial or
failed traces remain failures and do not undo edits. No silent retries.

Start the separate unchanged-baseline workspace with the fixed one-call limit:

```sh
script -q "$ICODE_RUN/limit-terminal.txt" .venv/bin/python -B -m harness.cli --mode tools --model openai/gpt-4.1-mini --workspace "$ICODE_RUN/limit" --max-model-calls 1
```

At You > enter:

```text
Use read_file to read factorial.py. Do not edit any file. After receiving the
result, summarize the current program briefly.
```

Expect one model attempt, one read, result retained locally, stop call_limit and
no patch. Expected trace: root + model + read = 3 spans, root call_limit and count
1. If the model returns final text without tools, record model_finished; that
outcome does not demonstrate a low-limit tool stop. Do not repeat without approval.
No initial source dump is injected in either run. The limit copy must remain
byte-identical to baseline, irrespective of what the full run produced.

## 11. Evidence and Protected Files
Save exact approved prompt/contracts, selected model/caps, baseline and candidate,
fixture data, before/after hashes, terminal logs with approvals/failures, stdout,
stderr, exit statuses, call counts/stop reasons and Respan IDs/screenshots.
Obtain available usage from per-model spans/account records; current CLI does not
save aggregate usage or raw conversation. Mark missing measurements unavailable;
Respan's calculated cost is not necessarily a provider-reported charge.
Exclude keys, raw headers, .env and private account details from logs and video.

Verify protected hashes before any promotion:

```sh
.venv/bin/python -B - <<'PY_VERIFY'
import hashlib, json, os
from pathlib import Path
root = Path(os.environ['ICODE_RUN'])
expected = json.loads((root / 'protected-hashes.json').read_text())
assert all(Path(name).is_file() and hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest
           for name, digest in expected.items())
assert (root/'limit/factorial.py').read_bytes() == (root/'baseline.txt').read_bytes()
print('Protected files and limit copy unchanged')
PY_VERIFY
git diff --no-index -- "$ICODE_RUN/baseline.txt" "$ICODE_RUN/full/factorial.py"
```

For git diff --no-index, exit 1 means differences were found; it is not a test
failure. Save the actual diff separately without overwriting source/evidence.
Review that only authorized additions/dispatch changed. A route behavior pass
does not replace native-tool/trace evidence; a successful loop does not establish
route correctness. Milestone completion requires the required evidence, not just
an accepted patch. No historical M1–2 comparison is rerun or reclassified.

## 12. Promotion After Successful Verification — Separate Approval
Do not execute a copy command yet. After behavior, backward compatibility,
call-limit evidence, live Respan and integrity checks pass:
1. Freeze source/fixtures/logs and record the verified candidate's SHA256.
2. Ask the student to approve the concrete diff and promotion to demo_workspace.
3. Recheck that the main file still matches baseline and candidate still matches
   its verified hash; stop on any concurrent change.
4. Preserve the old main bytes in the immutable experiment baseline. Publish the
   verified candidate bytes to demo_workspace/factorial.py with permission
   preservation and same-filesystem atomic replacement, only after approval.
5. Verify the main hash equals the candidate hash. Run isolated smoke checks on
   that exact published version; preserve the candidate/evidence unmodified.
6. Record provenance between baseline, candidate and promoted hashes. Milestones
   1–2 history/evidence stay intact. Commit and push each require separate approval.

Do not rerun generation for promotion, hand-repair the source, copy fixture JSON
into source files or discard earlier failures. If checks fail, preserve evidence
and request a separately authorized iCode repair run. No promotion or live run
is authorized by this plan.

## Closure Boundary — Actual Route-Count Demonstration (2026-11-27)
The student completed the native-tools requirements with a smaller route-count
extension and explicitly approved its promotion. The successful run, Docker
checks, limit run and student-observed Respan trace are recorded in README.md.
This historical RoutePlanner plan is preserved, not relabeled as executed. The
full RoutePlanner implementation remains unimplemented and future authorization
is required; no Codex-generated RoutePlanner code was added.
