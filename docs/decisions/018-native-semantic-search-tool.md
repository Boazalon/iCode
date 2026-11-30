# 018: Expose local semantic search as a native workspace tool

## Date
2026-11-30

## Status
Accepted by the student on 2026-11-30 after stage-two index/cache verification.
Native integration and mocked offline verification were authorized at that
checkpoint. The later four-question experiment and release were separately
accepted; final verification/publication are recorded in the M6 closure.
OpenRouter calls remain prohibited during release.
Implementation commit: release commit with subject
`feat: add local semantic code search and indexing`.

## Context
The model needs to locate code by meaning and then request the matching lines
through the existing read_lines tool. The index already refreshes before search
and handles local CPU embeddings, cache reuse and Workspace filtering. Its
results need an additional human-readable block label. Existing edit approvals,
snapshots, test protection, tool-call IDs and the model-call budget must remain
authoritative. Semantic activity must not broaden M5's trace-content exception.

## Considered Options

| Option | Advantages | Disadvantages |
| --- | --- | --- |
| Thin native adapter to SemanticIndex.search | Reuses validated refresh/ranking/security; existing tool loop handles IDs and call limits | Small schema/dispatch/prompt/trace additions and block metadata extension |
| Implement search directly inside WorkspaceTools | Few initial indirections | Duplicates indexing and error logic, making security/refresh behavior diverge |
| Insert semantic source context into every prompt automatically | No explicit discovery call | Unnecessary model loads/content, obscures tool use and conflicts with request-only discovery |

## Decision
- Add `search_semantic({query})` to native definitions. Accept only query; the
  existing engine validates its type/length/token limit. Use the engine's
  default top three distinct results and its refresh-before-search path.
- Construct one SemanticIndex per WorkspaceTools instance. Both its constructor
  and module imports are lazy with respect to optional ML libraries and weights.
  Other tools must work without the model or semantic dependencies installed.
- Add a bounded `name` field to engine results/cache metadata. Derive qualified
  function/method names and generic module-statement labels from the already
  parsed current AST, appending ranges for split blocks. Filter labels and never
  trust cached name strings. Recompute labels even when reusing vectors; this
  additive metadata does not change chunk text, hashes or model signatures.
- Return relative path, name, inclusive line range, score/hash and existing
  refresh coverage statistics. Add fixed, actionable messages to controlled
  engine errors. A successful zero-block index remains success with code
  `index_empty`, empty matches and coverage information; it is not an API error.
- Preserve existing orchestration and edit verification. Semantic search and
  read_lines are navigation only; read_file is still required before editing.
- Share physical-line splitting between AST indexing, read_lines and literal
  search. A Unicode separator inside a Python string must not shift the range
  returned by AST. Preserve source bytes and the existing terminal-EOL behavior.
- Trace the semantic tool's lifecycle, IDs and duration. Project only result
  count, truncation/skipped counts and allowlisted controlled codes, with a
  second allowlist at the trace boundary. Track whether feedback reached a
  later attempted model request. Do not trace query, matches, names, paths,
  scores, hashes, vectors, snippets or subsequent read_lines content.
- Use mocked provider/Respan responses and fake embeddings to verify native
  search -> returned range -> read_lines. Test errors, empty indexes, lazy
  loading, workspace exclusions, refresh, call limits and telemetry failure.
  Run the complete Harness suite with real HTTP blocked and dotenv disabled.

## Rationale
One existing engine remains responsible for semantic behavior. The adapter only
advertises/dispatches it and explains controlled outcomes. Current AST labels
avoid stale or injected cache names without re-embedding files. Metadata-only
telemetry provides observability without expanding source export permissions.

## Consequences
- Model selection, call-count accounting, call-ID correlation, edit approval,
  Docker verification, the demo and frozen M7 baseline are unchanged.
- Block names are navigation labels; identical function names in separate files
  remain distinguishable by path/range. They do not authorize edits.
- Partial coverage is explicit. Missing weights/dependencies produce local
  errors, with no implicit download or alternate library/model selection.
- The cached schema remains compatible: names are additive and regenerated
  from source; existing validated vectors can still be reused.
- All **515** Harness tests passed: 495 existing tests plus 20 focused native
  integration tests. The two existing exact tool-list assertions were updated
  mechanically for the new advertised tool; other existing test sources remain
  unchanged.
- A mocked three-request workflow consumed the actual search feedback, selected
  its returned path/range for read_lines and received the expected lines. IDs,
  the call ceiling, metadata-only trace projection and failure isolation passed.
- [Stage-three evidence](../experiments/milestone6/native-semantic-tool-2026-11-30/README.md)
  records verification. Real provider/Respan delivery and search quality are not
  established by mocked tests. The later four-question comparison was accepted
  unchanged; see the M6 closure for final release verification.
