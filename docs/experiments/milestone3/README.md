# Native tools: verified experiment and closure

Date: 2026-11-27. Status: M3 functionality verified and prepared for closure;
commit/push await explicit student approval. This is not a claim that the entire
exercise or its final video/submission is complete.

## Delivered scope
The instructor's Exercise 1 M3 requirements (official assignment, page 3) were
verified using the same factorial demo extended with `route-count N`. The full
JSON RoutePlanner in ADR 008 remains accepted planning material and is not
implemented. Later test-execution/search/multi-file/embedding tools are not added.

| Requirement | Evidence |
| --- | --- |
| Two native tools over direct OpenRouter calls | Dedicated client and loop, read_file/apply_diff only; successful live run below |
| Original tool_call_id results and continuation | Mock HTTP/history tests; live read -> edit -> final in three calls |
| Workspace confinement and original-version protection | Security/stale-source regression tests; limit/full copies separate |
| Preview and explicit approval | Successful log records `y`; earlier logs preserve cancellations |
| Call limit, count and stop reason | Full run 3/4, model_finished; separate regular-CLI limit run 1/1, call_limit |
| Respan with separate key | Student-confirmed dashboard observation of three model calls and two tools in order, displayed status 200 |

## Successful native run
Model: `qwen/qwen3-coder-next`. Output cap: 6000 tokens/request. Call ceiling: 4;
actual calls: 3. Stop: `model_finished`. Patch applied: yes; cancelled: no.
Read_file returned source before editing; apply_diff presented the processed diff
and waited for explicit approval. The final model call followed the tool result.
This was a model-originated tool request, not a hard-coded route-count edit.

- [Successful terminal publication copy](run-pNeIRP/published-logs/full-terminal-qwen-UdJJEJ)
- [Exact original tool argument](run-pNeIRP/patch-capture-kw29t697/patch-001-7x90hufg/model-response.redacted.txt)
- [Capture integrity metadata](run-pNeIRP/patch-capture-kw29t697/patch-001-7x90hufg/diagnostics.json)

The final request asked iCode to insert separate route-count handling, require
exactly one non-negative integer, reuse factorial(), return after the new command
and preserve all existing CLI behavior. No demo code was hand-repaired by Codex.
The raw captured diff lacks final LF; the approved tools-only normalization
appended exactly one LF. No EOF marker, code, header or prefix was inferred.

## Behavior and backward compatibility
[Full Docker results](run-pNeIRP/behavior-docker-ho1mk056/results.json): **21/21**
checks/comparisons passed in **33** disposable Docker executions. Route-count
inputs 4, 3, 0, 6 printed 24, 6, 1, 720 respectively. Negative, string, decimal,
missing and extra arguments failed with exit 1, no successful stdout and the
expected stderr. Twelve legacy cases matched baseline stdout, stderr and exit
code exactly, including --verbose before/after the number, +5, negative, invalid,
no arguments and extra arguments.

The pinned existing Python image ran with no network, non-root user 65534,
read-only root and a single read-only source bind mount, dropped capabilities,
no-new-privileges, memory/CPU/PID limits, env -i and a five-second execution timeout.
No repository, secrets or Docker socket were mounted. All containers were removed.
[Runner and summary](run-pNeIRP/behavior-docker-ho1mk056/) preserve the exact setup.

## Limit demonstration
[Regular CLI log](run-pNeIRP/published-logs/limit-terminal-qwen-Um39IG): same successful
request, Qwen, original `limit` copy, max_model_calls=1. Exactly one read_file
completed, one model call was counted, stop_reason=call_limit, patch_applied=no.
No second model call was made to consume the read result. The limit copy remains
byte-identical to baseline. This used the ordinary CLI, not the capture launcher.

## Respan dashboard verification
Successful trace: `1b72a62b75cb4863991c32fbe28c6190`. The **student** reported seeing
three OpenRouter calls and two tool invocations, read_file then apply_diff, in the
correct order with displayed status 200. This records a real dashboard observation
with attribution; no screenshot or independent API query is claimed.
[Observation record](run-pNeIRP/closure-zkl7wkmr/respan-dashboard-verification.json).

Limit trace: `e2db13c938144289a519dbbfb62e2f29`; ingestion is accepted in the log.
A separate dashboard observation of this limit trace was not reported. The CLI
continues to print dashboard verification pending generically; its behavior was
not changed during closure. Source, prompts, diffs, arguments and credentials
remain excluded from Respan export.

## Failures, investigation and approved fixes
1. Early terminal input was interrupted during input(). A separate temporary
   file-input launcher was proposed; later successful short requests were typed
   interactively. The incomplete attempt remains incomplete.
2. Initial patch_failed messages hid actionable details. Existing diagnostics
   were extended with controlled stages and Git reasons, without echoing code,
   paths or arbitrary exception text. Old failed diffs were not retroactively
   reconstructed when they had not been saved.
3. Exact local captures proved missing headers, unprefixed lines and wrong source
   context. Bounded supplemental diagnostics report multiple omissions after an
   existing rejection; Git still decides whether a patch applies.
4. Detailed M2 format rules/example were extracted into one shared source. Native
   calls put the diff in the tool argument; legacy diff output stays diff-only.
5. Source ends_with_newline is explicit metadata, computed from exact captured
   text. Tools instructions link it to the EOF marker; source is never normalized.
6. Qwen captures demonstrated missing terminal LF and, separately, missing EOF
   markers. Tools now complete only a recognized final diff line with one LF.
   This does not infer final source newline, fix context or repair code.
7. Structurally accepted proposals also changed legacy errors/argument handling
   or accepted extras. The student rejected them in Preview. Explicit examples
   and separate dispatch requirements eventually produced the accepted change.

The raw captures and failed results are preserved. Original terminal logs stay
local and ignored because they contain personal paths. Publication copies replace
only the repository's absolute path; [index with both hashes](run-pNeIRP/published-logs/index.json).
Models and prompts/implementation changed across exploratory trials: this is not
a controlled model ranking and does not replace the M2 comparison or future M7
comparison. A cancellation is not a successful edit.

## Run inventory
Calls/limit and outcomes below come from saved console summaries; missing values
remain unavailable. Individual files retain diagnostics and trace IDs.

| Log | Model | Calls/limit | Stop | Edit outcome |
| --- | --- | --- | --- | --- |
| [full-terminal-attempt2.log](run-pNeIRP/published-logs/full-terminal-attempt2.log) | `openai/gpt-4.1-mini` | not recorded/not recorded | `interrupted before summary` | no edit |
| [full-terminal-attempt3.log](run-pNeIRP/published-logs/full-terminal-attempt3.log) | `openai/gpt-4.1-mini` | 4/4 | `call_limit` | no edit |
| [full-terminal-attempt4.log](run-pNeIRP/published-logs/full-terminal-attempt4.log) | `openai/gpt-4.1-mini` | 4/4 | `call_limit` | no edit |
| [full-terminal-attempt5.log](run-pNeIRP/published-logs/full-terminal-attempt5.log) | `nvidia/nemotron-3-ultra-550b-a55b:free` | 4/4 | `call_limit` | no edit |
| [full-terminal-attempt6.log](run-pNeIRP/published-logs/full-terminal-attempt6.log) | `openai/gpt-4.1-mini` | 4/4 | `call_limit` | no edit |
| [full-terminal-capture-5z7rDJ](run-pNeIRP/published-logs/full-terminal-capture-5z7rDJ) | `openai/gpt-4.1-mini` | 4/4 | `call_limit` | no edit |
| [full-terminal-capture-lhhztl](run-pNeIRP/published-logs/full-terminal-capture-lhhztl) | `openai/gpt-4.1-mini` | 4/4 | `call_limit` | no edit |
| [full-terminal-qwen-EyePDY](run-pNeIRP/published-logs/full-terminal-qwen-EyePDY) | `qwen/qwen3-coder-next` | 4/4 | `call_limit` | no edit |
| [full-terminal-qwen-ObPzX8](run-pNeIRP/published-logs/full-terminal-qwen-ObPzX8) | `qwen/qwen3-coder-next` | 4/4 | `call_limit` | no edit |
| [full-terminal-qwen-UdJJEJ](run-pNeIRP/published-logs/full-terminal-qwen-UdJJEJ) | `qwen/qwen3-coder-next` | 3/4 | `model_finished` | applied |
| [full-terminal-qwen-ijwHCR](run-pNeIRP/published-logs/full-terminal-qwen-ijwHCR) | `qwen/qwen3-coder-next` | 4/4 | `call_limit` | no edit |
| [full-terminal-qwen-kEVWlu](run-pNeIRP/published-logs/full-terminal-qwen-kEVWlu) | `qwen/qwen3-coder-next` | 4/4 | `call_limit` | cancelled / no edit |
| [full-terminal-qwen-mCYYuo](run-pNeIRP/published-logs/full-terminal-qwen-mCYYuo) | `qwen/qwen3-coder-next` | 4/4 | `call_limit` | cancelled / no edit |
| [full-terminal.log](run-pNeIRP/published-logs/full-terminal.log) | `openai/gpt-4.1-mini` | 1/4 | `model_finished` | no edit |
| [limit-terminal-qwen-Um39IG](run-pNeIRP/published-logs/limit-terminal-qwen-Um39IG) | `qwen/qwen3-coder-next` | 1/1 | `call_limit` | no edit |

[Machine-readable run index](run-pNeIRP/closure-zkl7wkmr/run-index.json).
Live tokens, provider-reported cost and course-balance changes were not retained
in these artifacts: **unavailable**, not zero. No fresh API call was made to
obtain them. The enforced ceilings limit calls and output tokens, not dollars.

## Promotion and integrity
The student explicitly authorized promotion of the verified candidate, with no
new generation. Original main, baseline and limit SHA-256:
`e4ec8c53b9bea06a2f85105f7a85f6aa9fd184a44b4119755765d932b6810883`.
Verified full and promoted main SHA-256:
`5cff381238dcc93aaaf2a4dc2468a2736a19735801ceb74a781a6b14530c0adb`.

The [promotion record](run-pNeIRP/closure-zkl7wkmr/promotion.json) links exact
[original bytes](run-pNeIRP/closure-zkl7wkmr/original-main.factorial.txt) and
[candidate bytes](run-pNeIRP/closure-zkl7wkmr/verified-candidate.factorial.txt).
Promotion preserved permissions and used atomic replacement after checking both
hashes. Full/limit, raw captures, original logs and M1–2 evidence were not altered.
Four [Docker smoke checks](run-pNeIRP/closure-zkl7wkmr/promoted-smoke.json) passed on
the exact main copy. No generated demo code was executed on the host.

## Final local checks and publication
255 harness tests and 14 capture-wrapper tests passed with mocked model/tracing
HTTP. A test-data selector was corrected to pin the original ten rejected
captures instead of assuming every future capture must fail. No runtime harness
change was made during closure.

See the closure directory for the security audit and proposed Git path manifest.
`.env` was not read and remains ignored; .env.example contains empty settings.
Synthetic credential/path fixtures in tests are identified as such. Original
personal-path logs are ignored and preserved locally, with sanitized copies for
publication. AGENTS.md is local/ignored under the existing repository policy.
The empty test_runner.py placeholder and unrelated pre-existing scaffolding are
not part of the proposed M3 commit. No staging, commit, push or history rewrite
was performed.

## Remaining steps
Student review and explicit commit/push approval are still required to save a
working milestone revision in Git. Video/final-submission requirements remain
separate. RoutePlanner, test-execution tools and all later-milestone capabilities
are not claimed complete by this record.
