# Frozen grep versus semantic lookup experiment

Date: 2026-11-30. Current promoted multi-file demo, copied byte-for-byte into a
new experiment baseline and a separate disposable workspace. No Harness/demo/M7
source was changed, no OpenRouter call was made, and no commit or push occurred.

## Result

**grep: 3/4. Semantic: 2/4.** The four questions and queries were not changed.
No retrieval/model optimization, query warmup, retry or repeated baseline trial
was performed. Each question contributes at most one success.

| Question | Literal grep query | grep hit | Semantic hit |
| --- | --- | --- | --- |
| Where is factorial defined? | `def factorial` | Yes | Yes |
| Where is combinations defined? | `def combinations` | Yes | Yes |
| Where does the program reject inputs below zero? | `negative` | Yes | No |
| Where does the program display each intermediate multiplication step? | `multiplication` | No | No |

Each semantic query is exactly the corresponding full English question above.
The semantic model found definitions for questions 1 and 2. For question 3 its
first three blocks were tests, whereas the premarked answers were runtime input
rejection blocks. For question 4 it returned module documentation and two
verbose-output tests. Those were not the runtime printing block and were
correctly counted as misses. These observed results do not establish that
semantic retrieval improves this demo's lookup accuracy.

## Frozen inputs and answers

The protocol was saved before model/index preparation. Preparation indexed code
and printed a catalog only, with `queries_executed=0`. Before any experiment
lookup, the answer definition and corpus were frozen with SHA-256 files:

- [protocol.json](protocol.json):
  `a1ade1a12e0a9753fb5786653e6bd9f2473ca40d47bd1ff76c651873bbf7f8a6`.
- [definition.json](definition.json):
  `5d3f9f6be0492768a066f703c69d47380adb4a121fe091604ae1d1430cc75a4f`.
- [corpus.json](corpus.json) and its `.sha256` file: all **76** filtered blocks
  from **5** Python files, including the existing visible tests. No skipped
  files/blocks or partial coverage were reported.

Premarked correct blocks, using inclusive original line ranges:

| Question | Accepted implementation blocks | Why |
| --- | --- | --- |
| Q1 | `calculator.py:5–17` — `factorial` | Actual function definition |
| Q2 | `calculator.py:20–42` — `combinations` | Actual function definition |
| Q3 | `factorial.py:8–30` — `main:8–30`; `factorial.py:31–53` — `main:31–53` | Include the actual negative-condition/rejection pairs at 20–21, 31–32 or 44–45 |
| Q4 | `factorial.py:31–53` — `main:31–53` | Includes the intermediate-print loop at 48–50 |

The generic existing splitter produces two broad `main` blocks. Q3 and Q4 can
therefore share an accepted block. This granularity was fixed before lookup.
Tests, imports, documentation and usage text alone were not accepted as runtime
answers. A hit uses exact block ID equality, not a post-hoc overlap threshold.
For grep, a matching line anywhere inside an already accepted block counts as a
block-level hit, as required by the assignment.

The `baseline/` directory preserves the five original Python files. Experiment
definitions, evidence, model cache and M7 inputs are outside the indexed
workspace. The real JSON/vector cache stays in ignored
`.icode-cache/m6-comparison-2026-11-30/workspace/.icode-cache/`.

## Methods and timing boundaries

The unchanged `SemanticIndex` selects, filters, chunks, embeds and caches the
corpus. Both methods search exactly the filtered source spans projected from
that index. Metadata labels are not extra searchable content for either method.

Real **BSD grep 2.6.0-FreeBSD** (`/usr/bin/grep`) runs with `-n -F -e`, case
sensitively, on stdin containing only those spans. Blocks are ordered by
relative path and source range. Each emitted virtual line maps back to its
original path/range. Duplicate block IDs are removed before selecting the first
three. Exit code 1 means no match, not an execution failure.

Semantic lookup uses the real pinned `all-MiniLM-L6-v2` model on CPU, with the
unchanged engine's top three, cosine ordering and refresh-before-search.
`TimedIndex` only measures the existing refresh method; it does not change
retrieval. No alternate model, reranker, threshold or query-specific hint is used.

Lookup timing starts after setup:

- **grep:** real subprocess start, stdin transfer/search, output parsing,
  original-line mapping and top-three deduplication. Corpus projection is setup.
- **Semantic:** query tokenization/encoding, cosine ranking and result assembly.
  The measured refresh duration is subtracted from the full `search()` duration
  and reported separately. The full actual tool-engine call time is also shown.
- Each fixed query is run once, in Q1→Q4 order, grep then semantic. No query
  warmup is performed. The first semantic inference's cost remains in Q1.
- These are functional single-run timings, not a stable performance benchmark.

### Setup, excluded from lookup

| Operation | Time |
| --- | ---: |
| Initial model import/load during preparation | 5.622330 s |
| Initial indexing/embedding/cache publication | 0.599893 s |
| Fresh search-process model import/load | 5.061196 s |
| Cached index refresh before the four questions | 0.021131 s |

The two model-load measurements belong to the separate prepare and run
processes; they are not added to each query. Full versions/environment are in
[preparation.json](preparation.json): CPython 3.14.7, Mac ARM64, macOS 27.0.1,
sentence-transformers 6.3.0, torch 2.15.0 and transformers 5.24.1. The pinned
model revision is `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`.

### All lookup times after indexing

| Question | grep lookup (ms) | Semantic lookup excluding refresh (ms) | Semantic refresh (ms) | Full semantic call (ms) |
| --- | ---: | ---: | ---: | ---: |
| Q1 | 13.596875 | 331.171417 | 16.417250 | 347.588667 |
| Q2 | 12.026584 | 8.644709 | 16.461750 | 25.106459 |
| Q3 | 9.218917 | 10.527376 | 17.933333 | 28.460709 |
| Q4 | 11.715625 | 10.187707 | 143.488084 | 153.675791 |
| Total, four questions | **46.558001** | **360.531209** | **194.300417** | **554.831626** |
| Mean per question | **11.639500** | **90.132802** | 48.575104 | 138.707907 |

The first semantic lookup and Q4 refresh were slower than the others. Their
measurements are retained without rerunning or discarding them. No causal
performance diagnosis is claimed from a single pass.

## Exact top-three results

The order below is the returned order, not grouped by correctness. Semantic
numbers are cosine scores, rounded here to six decimals; JSON retains full
precision. A check mark means a premarked implementation block.

### Q1: Where is factorial defined?

grep query: `def factorial`. Semantic query: `Where is factorial defined?`

- grep, 13.596875 ms, hit: `calculator.py:5–17` — `factorial` ✓.
- Semantic, 331.171417 ms excluding refresh, hit:
  1. `calculator.py:5–17` — `factorial`, 0.707898 ✓.
  2. `tests/test_factorial.py:13–13` — `module.ImportFrom`, 0.637499.
  3. `calculator.py:1–3` — `module.Expr`, 0.554527.

### Q2: Where is combinations defined?

grep query: `def combinations`. Semantic query: `Where is combinations defined?`

- grep, 12.026584 ms, hit: `calculator.py:20–42` — `combinations` ✓.
- Semantic, 8.644709 ms excluding refresh, hit:
  1. `calculator.py:1–3` — `module.Expr`, 0.512930.
  2. `calculator.py:20–42` — `combinations`, 0.512644 ✓.
  3. `tests/test_combinations.py:19–22` — `TestCombinationsFunction.calculate`, 0.473242.

### Q3: Where does the program reject inputs below zero?

grep query: `negative`. Semantic query: `Where does the program reject inputs below zero?`

- grep, 9.218917 ms, hit:
  1. `calculator.py:5–17` — `factorial`.
  2. `factorial.py:8–30` — `main:8–30` ✓.
  3. `factorial.py:31–53` — `main:31–53` ✓.
- Semantic, 10.527376 ms excluding refresh, miss:
  1. `tests/test_factorial.py:83–86` — `TestFactorialCLI.test_negative_input_is_rejected`, 0.537067.
  2. `tests/test_factorial.py:136–140` — `TestRouteCountCLI.test_negative_input_is_rejected`, 0.484055.
  3. `tests/test_factorial.py:98–103` — `TestFactorialCLI.test_missing_input_is_rejected`, 0.470808.

### Q4: Where does the program display each intermediate multiplication step?

grep query: `multiplication`. Semantic query: `Where does the program display each intermediate multiplication step?`

- grep, 11.715625 ms, miss: no matching blocks; exit code 1.
- Semantic, 10.187707 ms excluding refresh, miss:
  1. `calculator.py:1–3` — `module.Expr`, 0.518232.
  2. `tests/test_factorial.py:71–75` — `TestFactorialCLI.test_verbose_before_number_prints_steps_then_result`, 0.388882.
  3. `tests/test_factorial.py:65–69` — `TestFactorialCLI.test_verbose_after_number_prints_steps_then_result`, 0.386498.

## Line-shift verification

The predeclared edit prepended exactly two LF bytes to `calculator.py` in the
disposable workspace only. The frozen baseline and main demo were not edited.
[line-shift.diff](line-shift.diff) and `after/calculator.py` preserve the edit.

- Old accepted block: **`calculator.py:5–17`**.
- New accepted block: **`calculator.py:7–19`**.
- Block text and SHA-256 stayed identical.
- Explicit refresh: **121.851834 ms**, 3 blocks re-embedded in the changed file,
  **73 reused**, 76 total, no truncation/skips.
- The exact same Q1 grep and semantic queries both hit the new range.
- Repeat grep lookup: 10.346625 ms. Repeat semantic lookup: 8.196750 ms plus
  16.621041 ms refresh, full call 24.817791 ms.
- `read_lines` returned the updated range and matched the original block text.

The repeat is a refresh check and is not included in either hits-out-of-four
score or baseline timing totals. [line-shift.json](line-shift.json) contains all
three returned semantic blocks, updated targets, counts, hashes and range-read
evidence. Original/edited file SHA-256 values are respectively
`27504af2c70b2323e69cb825c91c8f88280e178b55a5abfa30df6ac4e253de83` and
`cd7eed6933407f31b6d2e7fc07e526d3aa63e83adfe5696f4faa05ed779661f5`.

## Evidence, checks and video

- [console.txt](console.txt): concise terminal-ready display of both queries,
  all returned blocks, scores, times, hit flags, totals and the changed range.
- [results.json](results.json), `q1.json`–`q4.json`: actual single-pass results,
  including raw grep stdout with virtual stdin line numbers and full timings.
- `grep-input.txt` and [corpus.json](corpus.json): the identical baseline text
  population and its original path/range mapping, with no embedding vectors.
- Frozen `protocol.json`, `definition.json`, `preparation.json` and hashes:
  chronology and premarked answers, kept unchanged after results.
- `integrity.json`: byte-preservation of previous evidence, Harness/tests, main
  demo and M7 baseline, unchanged definition hashes and model artifacts.
- `implementation-sha256.json`: the unmodified Harness used for the experiment
  and the experiment-only runner/checks.

Four bookkeeping tests passed before the fixed-question run. They use synthetic
queries/blocks to check real literal/case-sensitive grep, original-line mapping,
deduplication before top three, valid no-match exit and one-hit-per-question
scoring. They do not exercise or tune the four fixed questions. No Harness
feature or dependency was added, and the earlier Harness results are preserved.

For the M6 portion of the video:

1. Open `definition.json`: point to the four unchanged query pairs and marked
   implementation ranges. Show the hash and preparation's zero-query count.
2. Display `console.txt`. For one question, point to both query strings and
   returned blocks; explain whether either helped. Q3 clearly shows the
   difference between tests describing behavior and implementation enforcing it.
3. Point to **3/4 versus 2/4** and the lookup times. Explain the separate
   model/index setup and refresh timings and retain the slow first measurement.
4. Open `line-shift.diff`, then the before/after ranges in `line-shift.json`.
   Point to **5–17 → 7–19**, both successful repeated queries and the returned
   current lines. The main demo and M7 starting revision stay unchanged.

Reading these saved files replays the evidence without making another query.
Reproducing the full run requires a separately named fresh experiment/evidence
copy; the script refuses to overwrite result files. Do not reset this workspace
or alter the frozen inputs to improve the recorded outcome.

The prepare and run processes used macOS `sandbox-exec` with network denied,
an EPERM loopback probe and a zero-attempt Python network audit. Children had no
provider credentials; `.env` was not read. Source/demo code was parsed and read,
never imported or executed. No Respan/provider traffic was needed.
