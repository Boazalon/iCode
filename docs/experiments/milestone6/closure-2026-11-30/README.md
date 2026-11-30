# Semantic search release closure

Date: 2026-11-30. The student accepted all four implementation/experiment stages,
approved closing M6 and explicitly authorized focused staging, the commit
`feat: add local semantic code search and indexing`, and a normal push to main.
No history rewrite, OpenRouter request, further retrieval experiment, model
change, optimization or M7 work is authorized or performed.

## Assignment requirement verification

The official assignment's Exercise 1, item 6 and its corresponding video bullet
were reviewed before release. There is no minimum hit-rate requirement.

| Requirement | Verified evidence |
| --- | --- |
| Functions/short code blocks and local embeddings | General AST-based splitter, pinned MiniLM CPU runtime; earlier actual offline/model checks preserved |
| Callable search tool | `search_semantic({query})` in native definitions and dispatch; mocked model search → read_lines with matching IDs |
| Return paths and line ranges | Relative path, current block name, inclusive ranges, cosine score/hash; physical-line agreement across AST and read_lines |
| Cache and update adds/edits/deletes | Per-file hashes, validated JSON, unchanged-vector reuse; unit and preserved real-model add/edit/delete checks |
| Four questions: two exact names, two plain English | Frozen protocol/definition in the accepted comparison |
| Mark answers before search | Definition hashes and preparation's zero-query count; accepted block ranges fixed before lookup |
| Print both queries/results and first three distinct blocks | Real literal grep and unchanged semantic engine search the same 76 filtered blocks; console/JSON preserve ordered results |
| Hits out of four and lookup time after indexing | Accepted grep 3/4, semantic 2/4; query encoding included; setup and refresh/full-call timing reported separately |
| Edit, refresh and repeat a search on current lines | Experiment-only two-LF insertion; factorial 5–17 → 7–19; both unchanged Q1 queries found the new range |
| Video evidence | Comparison README/console and before/after diff/range-read evidence include a video checklist |

The result is deliberately preserved as **grep 3/4, semantic 2/4**. Missing
answers remain misses. The first slow semantic lookup and slow Q4 refresh remain
in the timings. The comparison was not rerun during closure.

## Final checks actually executed

- **515/515 Harness tests passed**, zero failures/errors/skips, 6.300 seconds
  including collection. dotenv loading disabled; actual requests HTTP blocked.
  Provider/Respan/Docker interactions in this suite are mocked.
- **44/44 main demo tests passed in real isolated Docker**, exit code 0,
  cleanup confirmed, 7.373 seconds overall with the unchanged 15-second suite
  timeout. The existing runner inspected network-none, non-root, read-only,
  no-secrets/resource restrictions before execution. No host demo execution.
- Fresh **CPython 3.14.7** virtual environment: wheel-only installation using
  `requirements-semantic.txt` and the recorded constraint snapshot succeeded in
  43.172 seconds. All 50 constrained runtime distributions matched; pip was
  26.2.1. `pip check` returned `No broken requirements found.`
- Fresh-environment library imports, lazy WorkspaceTools construction and CLI
  help passed. Library verification ran under an OS network-deny policy. No
  model was loaded or queried and no weights were downloaded during closure.
- Original environment, model artifacts, demo, frozen M7 baseline/request/tests
  and prior experiment evidence were checked for byte preservation.

Machine-readable final results: [harness-tests.json](harness-tests.json),
[demo-docker.json](demo-docker.json), [fresh-install.json](fresh-install.json),
`integrity.json` and `security-review.json`.

## Installation/documentation review

[The fresh installation guide](../../../installation.md) now documents the
base/optional dependency relationship, tested Python/platform, pinned versions,
one-time pinned model preparation, SHA-256 checks, ignored cache locations,
offline checks and Docker prerequisites. It does not use historical evidence
scripts as bootstrap commands: those scripts can overwrite their own historical
measurement destinations. No implementation change was made in this closure.
The recorded model manifest and all ten cached artifacts still match.

The historical runtime and index checks remain evidence of real CPU/offline
inference; this release did not repeat those experiments. A fresh download was
not needed. The temporary fresh environment was used only for installation
validation; the existing `.venv` and Python remain unchanged.

## Security and staging scope

Only reviewed M6 source/tests, optional dependency specification, installation
documentation, ADRs 016–018 and M6 evidence are publication candidates. No
`.env`, keys, model weights, actual embedding vectors, virtual environment,
dependency cache, instructor PDF, local agent instructions or private raw logs
are included. Two absolute-user-path pattern matches are deliberately synthetic
unit-test fixtures for redaction/failure handling, not actual personal paths.

Existing untracked `demo_workspace/.gitkeep`, `tests/.gitkeep` and
`docs/experiments/milestone1/factorial.incomplete.txt` are unrelated and left
untouched/unstaged. Historical private paths/raw evidence remain excluded by
the existing `.gitignore`; all M6 caches remain under `.icode-cache/`.

Frozen baseline/edited source and the derived grep-input/terminal transcript
retain original whitespace byte-for-byte. Whitespace checks verify their
existing hashes and exclude only those evidence files from the new-source
check; no accepted evidence is normalized to satisfy a formatting check.

## Accepted comparison and demonstration material

The [comparison report](../grep-semantic-2026-11-30/README.md),
[terminal display](../grep-semantic-2026-11-30/console.txt), frozen definition,
result JSONs and line-shift evidence are published together. For the video,
show one pair of queries/results, both hit counts and lookup times, separate
model/index setup, and the updated 7–19 range after the experiment-only edit.
Explain that tests describing behavior did not count as its runtime
implementation. Final video recording/submission is separate from M6 closure.

Real OpenRouter tool execution and new Respan ingestion were not requested or
attempted in this closure. Existing mocked native integration and the earlier
local model checks retain their stated validation limits. M7 has not started.

## Release reference

This closure is included in the release commit with subject
`feat: add local semantic code search and indexing`.
Resolve its full ID with:

```sh
git log -1 --format='%H' --grep='^feat: add local semantic code search and indexing$'
```

After committing, publication uses a normal `git push origin main`; local HEAD,
origin/main and the live remote main ID are compared. The final chat report
records the resulting commit ID and remaining git status.
