# 017: Cache bounded AST code embeddings and refresh before lookup

## Date
2026-11-30

## Status
Accepted by the student on 2026-11-30 following the Astra feasibility review
and local runtime verification. Stage two implementation and local tests are
authorized. Subsequent native-tool integration is authorized in ADR 018.
The four-question experiment, OpenRouter calls, commits and pushes remain
deferred at this decision checkpoint. The comparison is now accepted and
recorded in the M6 closure. Implementation commit: release commit with subject
`feat: add local semantic code search and indexing`.

## Context
Semantic lookup needs current code ranges and reusable local vectors without
indexing secrets, dependencies, generated files or experimental evidence. The
small Python demo does not need a search service. The verified runtime is
CPython 3.14 with all-MiniLM-L6-v2 on CPU; its input budget is 256 tokens,
including special tokens. Code must only be parsed, never imported or executed.

## Considered Options

| Option | Advantages | Disadvantages |
| --- | --- | --- |
| AST blocks, per-file hashes, JSON and full bounded scan before lookup | Simple, portable, handles deletion and shifted lines; reuses unchanged vectors | Reads current source every lookup; linear vector ranking |
| Rebuild and embed everything each time | Little cache invalidation logic | Repeats the most expensive work; fails the requested vector-reuse behavior |
| Database/vector index and filesystem watcher | More suitable for large live projects | Extra dependencies, lifecycle and recovery logic for no demonstrated need |

## Decision
- Extend CodeDiscovery with an internal-use public Python source snapshot,
  retaining descriptor-anchored no-link reads, byte/path/traversal limits and
  explicit partial-scan reporting. The snapshot is raw in-memory source, never
  a tool result or trace. Add experiment/evidence/baseline directory exclusions.
- Index permitted Python sources and visible test methods within the selected
  workspace. Parse original source using AST, then filter each line using M5
  redaction before token counting and embedding. Never persist raw snippets.
- Select functions/methods and module-level statements, descending into class
  bodies. Keep a candidate whole if it fits 40 lines and the model token budget;
  otherwise split at an AST statement boundary near its midpoint. Merge candidate
  ranges sharing physical lines (including semicolons), then fall back to
  line boundaries when necessary. Ranges never overlap. A single oversized
  line is omitted and explicitly counted, never silently truncated. This rule
  is independent of lookup questions and applies to every file.
- Import/load the optional embedding runtime only on first tokenization or
  embedding work. Object construction and valid unchanged-cache refresh need
  no model load. Use the existing pinned local snapshot, explicit CPU,
  local_files_only, offline Hub settings and Safetensors. Never download as a
  fallback. Check exact tokenizer lengths, including special tokens, before
  encoding source or query; reject oversized queries.
- Store a bounded JSON document at `<workspace>/.icode-cache/index.json`.
  Include schema/chunking versions, model ID/revision/dimension/token limit,
  source and filtered-text SHA-256, per-block line ranges/hash and unit vectors.
  The existing `.icode-cache/` Git exclusion covers all workspaces.
- Before every search, safely rescan sources. Reuse a file's cached vectors
  only when both hashes and the model/chunking signature match and its cached
  metadata/vectors validate. Rebuild an edited file's ranges and vectors in
  full. Removed, now-excluded, invalid or unreadable sources contribute no rows.
  Keep only observed current files after a partial scan and flag incompleteness.
- Treat cache input as untrusted: bounded regular single-link reads, no symlink
  directories/files, validated ranges/hashes/finite nonzero vector dimensions.
  Invalid JSON/schema/content rebuilds; unsafe filesystem objects fail safely.
  Publish via an exclusive temporary file and atomic replace in the anchored
  cache directory. An embedding/write failure returns no stale search results.
- Normalize vectors and rank by their dot product (cosine similarity), with
  deterministic path/range tie-breaking and distinct nonoverlapping results.
  Return relative paths, inclusive one-based line ranges, block hash and score.
  Preserve read_file as the only edit-snapshot authority.
- Keep fixed traversal/byte/file/chunk/result bounds. This synchronous local
  component assumes one CLI writer; no daemon, watcher, vector database,
  cross-file chunk reuse or worker pool is introduced.

## Rationale
Hashes detect edits including line shifts, and full current scans detect adds
and deletes without a watcher. File-level reuse is understandable and sufficient
for this workspace. JSON provides inspectable evidence, and exact cosine ranking
is cheap at this scale. Token-aware splitting prevents model truncation from
silently hiding the end of a returned block.

## Consequences
- Long single lines and invalid syntax can reduce coverage; results report
  skipped blocks/files and truncation instead of claiming exhaustive indexing.
- Existing M5 redaction remains heuristic; this is a non-sensitive educational
  workspace, not a guarantee of detecting every possible embedded secret.
- Changed files are fully re-embedded, even when only blank lines move. Source
  changes after the snapshot are detected on the next lookup; concurrent writers
  are not transactional. Fixed input limits bound work, not a native-library hang.
- No content-trace permission is broadened, and no model loop/tool is changed.
- Implemented in `harness/semantic.py` and the narrow `CodeDiscovery` snapshot
  extension. All **495** Harness tests passed, including **30** new focused
  tests; existing tests and demo sources remain unchanged.
- Real local CPU verification under an OS network-deny policy passed: 384-D
  vectors, token-aware splitting, explicit oversized-line omission, lazy model
  loading, exact reuse of unchanged cached vectors, shifted line ranges, adds
  and deletes. No model load was needed for a fresh object's unchanged refresh.
- Cache cleanup preserves unrelated files even after an exclusive-temp-name
  collision, and AST warnings cannot print raw source before filtering.
- [Verification evidence](../experiments/milestone6/semantic-index-2026-11-30/README.md)
  records results. Search quality, tool-loop integration and assignment
  completion were pending at the stage-two checkpoint. The later accepted
  comparison and release verification are recorded in the M6 closure.
