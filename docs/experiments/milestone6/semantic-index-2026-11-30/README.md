# Semantic index and cache verification

Date: 2026-11-30. Stage two only, after the student approved the runtime and
index design. The model loop and native tool definitions are unchanged. The
four-question demo/grep experiment has not been performed.

## Components and flow

- `CodeDiscovery.python_sources()` provides bounded raw source in memory through
  the existing safe Workspace reads. The snapshot is not a model tool or trace
  payload; its repr hides source. Experiment/evidence/baseline directories are
  now excluded alongside M5's secret, dependency, generated and hidden paths.
- `LocalEmbedder` imports the optional ML runtime and loads the pinned local
  MiniLM snapshot only when tokenization/encoding is needed. CPU, Safetensors,
  offline settings and `local_files_only` are explicit. Missing weights return
  a controlled error; there is no download fallback.
- `SemanticIndex.refresh()` safely rescans sources, parses AST, redacts content,
  validates/reuses cached vectors and atomically publishes current JSON.
- `SemanticIndex.search(query, limit=3)` refreshes before cosine ranking. It
  returns distinct relative path/range/hash/score records, without raw snippets.
  `refresh` statistics distinguish reused/new vectors and incomplete coverage.

See [ADR 017](../../../decisions/017-semantic-index-and-refresh.md) for the
approved alternatives, policy and limitations. New implementation is limited
to `harness/semantic.py`, the discovery snapshot/exclusion extension and tests.

## General chunking and refresh rules

Functions/methods and module statements are candidates; class bodies are
visited for their methods/statements. Candidates sharing physical lines are
merged, so semicolons cannot create duplicate/overlapping results. A candidate
fits when it has at most **40 lines** and **256 tokenizer tokens**, including
special tokens. Otherwise it is split near its midpoint using AST statement
boundaries, with physical-line fallback. A single oversized line is omitted and
counted explicitly. Neither embedding inputs nor source files are truncated or
rewritten. The rules contain no knowledge of lookup questions.

The JSON signature records schema/chunking versions and model ID, revision,
dimension and token limit. Each current file records raw-source and redacted-text
SHA-256 plus block ranges, content hashes, normalized vectors and coverage flags.
Raw snippets are not persisted. Both hashes must match before file-level reuse;
a changed file is fully re-embedded so moved ranges are recalculated. Deleted,
invalid, excluded or unreadable files contribute no stale rows. A partial scan
keeps only files actually read and reports incompleteness. A file stopped by the
global chunk cap is marked incomplete and cannot become permanently cached as
fully indexed.

Limits: M5 traversal/byte bounds, **200** eligible files, **1024** blocks,
**16 MiB** cache JSON, **200** query characters and **10** returned results.
Unsafe cache links/special files fail safely. Invalid JSON/schema/ranges/vectors
rebuild. Exclusive temporary writes plus atomic replacement preserve the old
cache on failure. Failures return no stale search matches. The component assumes
a single synchronous CLI writer; it has no watcher, vector DB or worker pool.

## Executed unit/regression checks

Final result: **495/495 passed**, zero failures, errors or skips, in **5.786 s**.
This comprises all **465 existing** tests and **30 new** semantic tests.
See [harness-tests.json](harness-tests.json) and [harness-tests.txt](harness-tests.txt).

The suite disabled dotenv loading and blocked actual requests HTTP; OpenRouter,
Respan and Docker were mocked as in the previous Harness suite. No live provider
or Docker verification is claimed. New tests use fake embeddings so the ordinary
Harness suite remains independent of optional ML dependencies and model weights.

New coverage includes:
- Lazy imports/construction, unchanged refresh without tokenizer/model work,
  reuse across new index objects, model/chunk signature invalidation.
- AST functions, decorators, async functions, visible test methods, long blocks,
  semicolons, exact token budgets, CRLF and physical Unicode line accounting.
- Adds, edits, deletes, moved lines, new exclusions, invalid syntax/UTF-8/NUL,
  partial byte/file/chunk coverage and recovery after a chunk limit.
- Redaction before embedding, changed redaction policy, suppressed raw-source
  AST warnings, no source in cache or snapshot repr.
- Symlinks, swapped source parents, hardlinks, FIFOs, unsafe cache locations,
  invalid JSON/ranges/vectors, cache byte limits and path injection.
- Cosine ranking, distinct results, ties, invalid queries, missing weights,
  atomic replacement failures and exclusive-temp collisions preserving files.

Reproduce the focused suite without weights:

```sh
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B -m unittest discover -s tests -p test_semantic.py -v
```

Reproduce the full offline Harness suite:

```sh
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B - <<'PY'
import unittest
from unittest.mock import patch
with patch('dotenv.load_dotenv'), patch('requests.sessions.Session.send', side_effect=AssertionError('Network disabled')):
    result = unittest.TextTestRunner().run(unittest.defaultTestLoader.discover('tests'))
raise SystemExit(not result.wasSuccessful())
PY
```

## Executed real-model check

[check_index.py](check_index.py) used a disposable workspace under ignored
`.icode-cache/`. Fixtures were inert strings, never imported or executed. No
demo project questions or grep comparison were used.

The final process ran on **Python 3.14.7**, ARM64, **CPU**, under macOS
`sandbox-exec` with `(version 1)(allow default)(deny network*)`. A loopback probe
failed with **EPERM (1)**. A subsequent Python network audit observed **zero**
attempts; native networking was also denied by the OS. The child received no
provider credentials, and no `.env` was read.

Actual results in [real-model.json](real-model.json):

| Step | Embedded | Reused | Indexed blocks | Observation |
| --- | ---: | ---: | ---: | --- |
| Initial refresh | 8 | 0 | 8 | Long function split; one oversized line omitted explicitly |
| Fresh object, unchanged refresh | 0 | 8 | 8 | Model stayed unloaded; identical cached vectors preserved |
| Add/edit/delete refresh | 7 | 2 | 9 | New file added, oversized file removed, edited ranges shifted by two lines |
| Single synthetic lookup | 0 | 9 | 9 | Three distinct current ranges ranked by cosine |
| Delete added file | 0 | 8 | 8 | Removed file absent from JSON and current rows |

All vectors had **384** finite normalized coordinates. The shifted multiplication
function was returned at lines **3–5**. The entire final validation took
**4.950 seconds**, including lazy ML loading and all assertions; this is a
functional smoke measurement, not a lookup benchmark.

The script refuses to overwrite its result file. For a later run, select a
separately named evidence copy/destination. The recorded command was:

```sh
sandbox-exec -p '(version 1)(allow default)(deny network*)' \
  .venv/bin/python -B docs/experiments/milestone6/semantic-index-2026-11-30/check_index.py
```

Nested sandbox setup needs permission from the parent execution environment.
Library/package versions are the unchanged versions in the earlier
[runtime verification](../local-embedding-smoke-2026-11-30/README.md).

Preliminary successful runs are retained under `*-initial.json`,
`*-before-temp-guard.json` and `*-before-overlap-merge.json`. The unsuffixed files
are the authoritative final verification after review fixes. The initial run's
tokenizer diagnostic concerned the intentionally oversized input, which was
counted and omitted before inference; token-count diagnostics are now disabled
without enabling truncation. No compatibility fallback was needed.

## Integrity and limits

`integrity.json` records unchanged original test/demo hashes, prior experiment
evidence and untouched tool-loop/CLI/tracing code. `implementation-sha256.json`
records the final implementation and test source used for verification.
Cache files stay outside Git under `.icode-cache/`, including nested workspace
caches. No weights or vectors from this disposable check were added to Git.

Redaction remains heuristic. Invalid code and individually oversized lines can
reduce coverage; callers must inspect the coverage counters. Writes occurring
after a scan are detected next time, rather than handled as a filesystem
transaction. Input/work bounds do not provide a hard timeout for a hung native
library. Search relevance and completion of the full semantic-search milestone
remain unverified until the later approved integration and comparison stages.

No OpenRouter request, commit or push was performed.
