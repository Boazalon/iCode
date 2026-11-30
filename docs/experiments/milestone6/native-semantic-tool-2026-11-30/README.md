# Native semantic tool integration verification

Date: 2026-11-30. Stage three was explicitly authorized after acceptance of the
semantic index/cache. No OpenRouter request, commit or push was performed.
The four-question demo/grep experiment remains pending.

## Implementation

`search_semantic({"query":"..."})` is advertised as a native tool in the existing
tools loop. It delegates directly to `SemanticIndex.search`, preserving the
engine's refresh-before-lookup behavior and default top three. No indexing,
embedding, ranking or Workspace policy is duplicated in the adapter. The model
cannot supply a root, cache path, model, limit or execution command.

Each match contains relative `path`, AST-derived `name`, inclusive
`start_line`/`end_line`, cosine `score` and content `hash`. Existing refresh
statistics report coverage and reused/new vectors. Names use qualified functions
and methods, generic module-statement labels, and a range suffix for split
blocks. Names are filtered/bounded and recomputed from current syntax, including
when validated vectors are reused. Old caches without names remain usable;
injected cached names are replaced without embedding again.

The engine object is constructed per WorkspaceTools instance. Its module and
constructor do not load optional ML libraries or weights. Actual semantic work
retains the pinned local CPU/offline runtime verified in earlier stages; no
download fallback or alternate model/library is added.

Fixed messages explain missing weights/dependencies, model mismatch, cache
failure, oversized queries and computation/search errors. A successful index
with zero searchable blocks returns `status=success`, `code=index_empty`, empty
matches and coverage statistics. This does not claim that no code exists when
indexing was partial. Unexpected local exceptions are converted to a controlled
failure without exposing their text or retrying the action. Keyboard interrupts
remain handled by the existing outer loop.

Physical line splitting is shared by indexing, read_lines and literal search.
Unicode separators inside Python literals cannot shift subsequent AST ranges;
LF/CRLF/CR and terminal-EOL semantics remain supported without rewriting bytes.
The existing filtered-text hash's terminal-empty-line representation is retained
so old valid vectors can still be reused.

Neither semantic search nor read_lines authorizes editing. `read_file` remains
required to capture the exact source snapshot before apply_diff. Patch approval,
test protection and automatic isolated verification are unchanged.

## Trace privacy

The existing native tool envelope supplies call IDs, parent/model linkage,
rounds, outcome and timing. Semantic tool-end events project only result count,
truncation/skipped counts and controlled codes; the Respan boundary separately
validates these primitive fields and bounds.

Semantic query, matches, names, paths, line ranges, scores, hashes, vectors and
source snippets are not exported. Subsequent read_lines content remains absent
from traces. `feedback_in_model_request` becomes true only after a later model
HTTP attempt includes the result in history; last-budget or failed-preflight
feedback is not claimed as sent. In these tests the HTTP attempts are mocked.
The prior M5 search_text excerpt exception is not broadened.

## Executed verification

**515/515 passed**, zero failures, errors or skips: 495 previously existing
tests plus **20 new** integration/boundary tests. Full collection and execution
took **5.994 seconds**; unittest's execution-only figure was 5.778 seconds.

See [harness-tests.json](harness-tests.json) and [harness-tests.txt](harness-tests.txt).
dotenv loading was disabled and actual requests HTTP was blocked. Provider,
Respan and Docker responses were mocked. Optional embeddings were fake; real
local CPU/offline inference was verified in the earlier preserved
[index evidence](../semantic-index-2026-11-30/README.md), and was not rerun here.

The focused suite covers:

- Strict native schema, natural-language query delivery and default top three.
- A model response that requests search, then consumes its actual feedback to
  construct read_lines arguments, then receives the corresponding numbered code.
- Original tool_call_id matching, initial request-only context and unchanged
  final model-call accounting.
- Refresh on each native search and unchanged-file vector reuse.
- Current qualified names, compatible unnamed caches and rejected injected names.
- Lazy imports/model loading, actual missing-local-weight handling, fixed error
  messages, unexpected exceptions, oversized queries and empty indexes.
- Workspace exclusions, partial-coverage counters and no semantic edit snapshot.
- Unicode physical-line alignment and shifted ranges after an edit.
- Final-budget feedback, duplicate IDs rejected before side effects, preflight
  without a model attempt, trace record/export failure without retries.
- Privacy allowlists excluding code/vectors/paths and invalid primitive types.

[mock-workflow.json](mock-workflow.json) records the actual successful mocked
workflow from the full suite. Its embeddings/scores are synthetic test values,
not relevance measurements. The model made three mocked requests: search,
read_lines and final response. Search returned `multiply` at `factorial.py:1–2`;
the next request used exactly that path/range and received the two expected
lines. The original call IDs were `semantic_1` and `lines_1`. The saved semantic
trace span contains only approved metadata and marks feedback as supplied.

This artifact includes inert fixture code for local verification; those lines
were in model tool feedback, not the Respan trace span. No real provider or
Respan dashboard delivery is claimed.

## Reproduction

From the repository root, without weights or provider access:

```sh
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B -m unittest discover -s tests -p test_semantic_integration.py -v
```

Full Harness regression with real HTTP blocked:

```sh
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B - <<'PY'
import unittest
from unittest.mock import patch
with patch('dotenv.load_dotenv'), patch('requests.sessions.Session.send', side_effect=AssertionError('Network disabled')):
    result = unittest.TextTestRunner().run(unittest.defaultTestLoader.discover('tests'))
raise SystemExit(not result.wasSuccessful())
PY
```

## Integrity and scope

[ADR 018](../../../decisions/018-native-semantic-search-tool.md) records the
decision and authorized scope. `integrity.json` records the byte-preserved demo,
all earlier experiment evidence including M7's baseline/manifest, and unchanged
editor/runner modules. Existing read_file/apply_diff/create_file/run_tests method
source is also compared with the original Git version. Only the two existing
exact tool-name list assertions changed in the old test suite.

`implementation-sha256.json` identifies the final source used for the tests.
No cache or model weights are tracked. The feature remains bounded and subject
to the existing index limits and heuristic redaction policy. Live tool support,
provider delivery, real Respan ingestion and four-question retrieval quality
remain outside this stage's verification.
