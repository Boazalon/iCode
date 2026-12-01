# 008: Evolve the factorial demo into an offline RoutePlanner

## Date
2026-11-24

## Status
Future demo scope superseded on 2026-11-29: the student chose a combinatorial
calculator extending factorial instead of RoutePlanner; see
[ADR 010](010-bounded-code-discovery-and-search-traces.md). No demo changes are
authorized in the current discovery task. The prior decision and experiment
history below remain preserved; the full RoutePlanner was not implemented.

Accepted for the student's RoutePlanner behavior, architecture and corrected
roadmap specified below. Supersedes this ADR's earlier proposed implicit-start,
JSON-only output and minimum-two-locations contracts. The student additionally
approved tools-only 6000 output tokens and the JSON
field spellings on 2026-11-26, authorizing the narrow harness change and offline
regression checks. RoutePlanner source implementation is still reserved for iCode;
no API call, key inspection, commit, push or promotion is authorized for Codex.
Implementation commit: none.

## Context
The official assignment requires developing the same demo over seven harness
milestones, with separate harness/demo folders and preserved earlier evidence
(`../assignment/Assignment _2.pdf`, pages 1–4 and 10–11). The current
`demo_workspace/factorial.py` has factorial(n), a numeric CLI and --verbose;
there is no route planner. The student explicitly chose to extend this file,
retaining its old commands, outputs and behavior, rather than replace the demo.

ADRs 006–007 provide native tools, approval, bounded model calls and tracing.
Their file tools support existing Python sources, not JSON files. Runtime JSON
loading by the demo is separate from what the model's read_file tool can access.
No tool capability expansion is necessary for data fixtures supplied separately.

## Considered Options
| Decision | Alternatives / trade-offs | Approved choice |
| --- | --- | --- |
| Demo evolution | Keeping factorial alone is smaller; replacing it loses continuity; extending it requires compatibility checks | Extend the same factorial.py and reuse factorial(n). |
| CLI | A separate subcommand isolates new parsing; mixing flags into the old numeric command risks changed errors | `route FILE`, optionally `--json`; preserve legacy commands. |
| Start | First location is compact but restricts input; explicit start needs membership validation | JSON start name, independent of location order. |
| Distances | Decimal, symmetric-only or sparse matrices add rounding, restrictions or no-route logic | Complete directed non-negative integer meters, zero diagonal; off-diagonal zero allowed. |
| Search | Greedy is inexpensive but not guaranteed optimal; exhaustive enumeration is exact but factorial | itertools.permutations with a pre-search 100000-order budget; no fallback in M3. |
| Presentation | JSON-only is easy to compare; text-only is easier to read; separate solvers would drift | Text by default, --json from the same internal result. |

## Decision
### Commands and input
Support `python factorial.py route FILE` and `python factorial.py route FILE --json`.
Keep the existing numeric calculator, --verbose, stdout/stderr, usage and error
behavior intact. The route command has its own error handling; do not inherit
argparse's default exit 2 for route failures when the approved contract requires 1.

Load local JSON with required locations, start and distances fields. Locations
are a non-empty list of unique string names; start is a string matching one of
those names, not necessarily the first. Matrix rows and columns follow locations
exactly. Distances are complete directed non-negative integer meters. Every
diagonal entry must be zero; zero between different locations is valid. Reject
booleans explicitly despite bool being an int subtype. Do not require symmetry,
reorder locations, normalize names or add unapproved domain restrictions.

Reject missing/unreadable files, malformed JSON, missing fields, wrong types,
empty locations, duplicates, absent start, shape/size mismatches, invalid numeric
values and nonzero diagonals. Finite floats (including 1.0), negative values,
null, NaN and Infinity are not valid integer distances. Input files are read-only
from the application's perspective; no persistence or interactive input in M3.

### Search and budget
Let n be the number of other locations after excluding the fixed start. Compute
possible orders using the existing factorial(n). Before constructing or consuming
permutations, reject possible orders > 100000, explaining count and limit. No
partial search, symmetry shortcut, varying start, Greedy or Hybrid is permitted.

Otherwise score all destination permutations in their input order, including the
return edge. Count scored orders and keep the first strictly best route on ties.
For a single location, return [start], distance 0, possible orders 1 and evaluated
orders 1. Do not duplicate the start in that special route. All completed M3
solutions are exact and report optimal=true; a refusal is not a successful result.

### Output and architecture
Keep loading, validation, calculation and rendering separate within factorial.py.
Both renderers consume one shared internal result. The result contains algorithm,
route, total distance in meters, possible-order count, evaluated-order count and
optimality. Default output is readable text; --json emits one JSON result.
Successful route commands write stdout and exit 0. Route errors write a detailed,
controlled reason to stderr, exit 1 and emit no successful stdout result or
traceback. Preserve original factorial error text and behavior separately.

Approved on 2026-11-26: algorithm="brute_force", route, total_distance_m,
possible_routes, evaluated_routes, optimal are the public JSON fields/tag. Text
layout need not be byte-exact, but must present all six values and meter units.

Only the standard library is allowed. No Greedy/Hybrid, interactive entry,
application file writes, network, package installation or multi-file refactor now.
Implementation must be generated through iCode read_file/apply_diff, with Preview
and the student's explicit approval. Codex does not write/repair RoutePlanner
source. Earlier Milestones 1–2 artifacts, code versions and experiment outcomes
are not changed or rerun.

## Rationale
The same program gains a useful application of factorial while maintaining a
clear historical link to earlier milestones. Explicit start names decouple route
semantics from data order. Directed integer distances avoid symmetry assumptions
and rounding ambiguity. Exhaustive search makes optimality demonstrable on small
fixtures; the budget exposes its computational growth. Shared calculation avoids
text/JSON disagreements. Separate runtime isolation bounds risks the route count
alone does not address.

## Corrected Roadmap — Future Planning Only
| Milestone | Required harness work and planned demo evolution |
| --- | --- |
| M3 | Single-source RoutePlanner; verify native read/edit/approval, call limits and Respan. Manually check behavior in isolation. |
| M4 | Demo unit tests and harness test tool; run full suite after edits, print command/counts/failing test names and errors; return output/exit status to model, repair and rerun the same unchanged tests. Display timeout. No tests, launch failure or timeout means unverified. Disposable execution has no network or secrets. |
| M5 | Grow/split the demo using iCode; listing, line-range reading and textual search returning path/line/text. Plain-English request must edit at least two sources found by tools; start without filenames or repo dump. Trace the search evidence; exclude secrets, Git, dependencies and generated data. Hybrid is planned; interactive JSON persistence/immediate calculation from the earlier roadmap remains future planning, not M3 implementation. |
| M6 | Local code embeddings on functions/blocks, path/line results, cached index updated on add/edit/delete. Four pre-labeled queries: two exact names, two plain English; show grep/embedding queries and top three distinct results, hits out of four and post-index lookup time. Edit, refresh and repeat a lookup. |
| M7 | Two tool-capable models from different families on the same M5 multi-file task/baseline, visible tests, tools and call limit. Keep acceptance test outside workspace/prompts/index until both runs end. Same isolated acceptance execution; report ID, visible/acceptance results, calls, time and tokens/cost, including failures. Handle unavailable/unsupported models clearly. Personal feature selected on 2026-11-30: Budget Guard instead of Run Report, implemented only after the controlled comparison; include it in the planned Astra engineering review. See the [current planning notes](../../README.md#m7-planning-budget-guard-not-implemented). No feature implementation or experiment is authorized by this selection. |

Keep working milestone versions in Git only after separate authorization. Preserve
video evidence for early whole-file generation, diff comparison/bad-patch safety,
unchanged-test repair, traced multi-file search/edit, search comparison/refresh,
model comparison, low-limit stop and personal feature. General submission still
requires reproducible dependencies/example settings, private instructor access,
separate held-out test packaging, readable 5–8 minute Exercise 1 video, linked
assignment2.pdf, honest What was not done: section, and ZIP exclusions for secrets,
.env, .git, virtual environments/caches and recordings. Optional challenges are
not required. No future milestone is completed by this plan.

## Output-Token Decision — Approved 2026-11-26
Selected option B: TOOLS_MAX_OUTPUT_TOKENS=6000 for ask_model_with_tools only;
MAX_OUTPUT_TOKENS=3000 remains for ask_model and both legacy edit modes.
A planning estimate of roughly
130–220 added lines plus unified-diff context, tool-call JSON and explanatory
fields suggests around 3000–5000 output tokens for a maintainable complete patch.
This is not a tokenizer measurement or an observed model response; a compact
solution may fit 3000. Do not compress validation or remove approved behavior to
force a fit. A length-truncated response is rejected before tool execution.

| Option | Benefits | Risks / cost / authorization |
| --- | --- | --- |
| Keep 3000, one complete request | No code/config change; lowest output ceiling | Significant truncation risk; preserves failures rather than retrying automatically. |
| Raise tools-only cap to 6000 | Better headroom for one coherent patch and final turn within 4 calls | Approved and implemented on 2026-11-26; whole-file/diff stay at 3000. Increases maximum output charges for the 4+1 runs from $0.024 to $0.048 at the reference price. |
| Split into smaller independently reviewed runs | Smaller patches, clearer learning checkpoints | Needs a separate scope/extra-run budget approval. With read -> patch -> reread -> patch -> final, a straightforward single-session split needs five model calls, so it cannot be promised within the retained four-call cap. |

Do not change the 4-call full-run or 1-call limit-run budgets. Do not invent an
unsupported CLI output-token flag. Output strategy and JSON fields are now
approved and implemented/documented.
Live execution is still the student-controlled next step, not performed by Codex.

## Consequences
- Same factorial.py filename preserves current harness assumptions. Preview must
  show additions/routing without unintended legacy rewrites.
- Eight destinations (nine total locations) allow 40320 orders; nine destinations
  require 362880 and must stop before search. No factorial equals exactly 100000.
- Start-only and zero-distance inputs must not be rejected by stale validations.
- A route-count limit is separate from model-call/output limits and does not
  bound JSON parsing or factorial work on pathological data. Isolated execution
  timeout and resource limits remain required.
- No claimed optimality on timeout, validation failure, refusal or partial search.
- Metadata-only Respan acceptance is not proof of actual dashboard linkage or
  route correctness. Earlier 213 passing harness tests do not verify this demo.

## Verification and Authorization
See [integration plan](../experiments/milestone3/routeplanner-integration-plan.md)
for the full prepared English prompt, fixtures, expected results, terminal/Docker
instructions, tracing, costs and separately authorized promotion procedure.
The initial planning checkpoint changed documentation only. The 2026-11-26
amendment changes the narrow harness output cap and offline tests, not the demo.
No generated source, containers, keys or API requests were run/read.

## Narrow Harness Verification (2026-11-26)
All 214 offline tests passed, including a new regression proving request budgets
of 6000 for tools and 3000 for each legacy edit mode. Follow-up tools requests
are also checked. This does not verify generated RoutePlanner behavior or live
Respan ingestion. No demo or API execution, key inspection, commit or push occurred.

## Actual Delivery Boundary at Harness Closure (2026-11-27)

The student selected and approved promotion of the smaller route-count extension
created by iCode. It reuses factorial(n), validates one non-negative integer and
preserves all existing factorial behavior verified against the baseline.
The full RoutePlanner described in this ADR was not implemented: no JSON route
loading, distance matrix, route search, search budget or route output contract is
claimed. These remain accepted design/planning material, with implementation
reserved for future student authorization through iCode. No future milestone
placement is decided by this note. The instructor's actual M3 tool/trace/limit
requirements were demonstrated using the same evolving factorial program.

The student's explicit closure instruction separately authorized promotion of the
verified route-count bytes; it supersedes this ADR's earlier no-promotion checkpoint
for that concrete artifact only. See the experiment closure for hashes and tests.
