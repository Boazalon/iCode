# 016: Verify a local CPU embedding runtime before semantic search

## Date
2026-11-30

## Status
Accepted by the student on 2026-11-30 after the feasibility review with Astra.
That approval covered dependency installation, model download and CPU/offline
verification. Subsequent index/cache authorization is recorded in ADR 017,
and native search-tool integration authorization is recorded in ADR 018.
Implementation commit: release commit with subject
`feat: add local semantic code search and indexing`.

## Context
The next assignment requirement needs local code embeddings. The existing
environment uses CPython 3.14 on Mac ARM64 and must remain in place. Dependency
metadata alone cannot prove the model loads or runs offline on this machine.
The student explicitly authorized a runtime smoke test before implementation.

## Considered Options

| Option | Advantages | Disadvantages |
| --- | --- | --- |
| Sentence Transformers with PyTorch CPU | Straightforward model loading; sufficient for a small demo; no accelerator setup | Large transitive dependency footprint |
| PyTorch MPS | Potential acceleration on compatible Macs | Additional device behavior to validate; little demonstrated need here |
| ONNX runtime | Alternative local inference engine | More runtime/export configuration; unnecessary for the initial verification |

All options require trusted library/model artifacts and excluded local caches.
CPU is the smallest operational design, though its package footprint is large.

## Decision
- Preserve Python 3.14 and the existing `.venv` and existing package versions.
- Install wheel-only `sentence-transformers==6.3.0` and its resolved dependencies,
  including `torch==2.15.0`.
- Download the public `all-MiniLM-L6-v2` model at a recorded revision using
  Safetensors, explicit CPU inference and no trusted remote Python code.
- Keep model/package caches in Git-ignored `.icode-cache/`; `.venv/` remains
  ignored. Keep dependency metadata, artifact hashes and verification results
  separately as reviewable evidence.
- Encode an inert text example and code example, verify their dimensions, then
  repeat from a fresh process with networking denied by macOS and local-only
  model loading. Run the existing 465-test Harness suite with real HTTP blocked.
- Do not add the semantic index, search tool, provider calls or Git operations.

## Rationale
An actual runtime check resolves the immediate Python/Mac compatibility risk
without committing to accelerator support or implementing an unverified index.
Separate import/load timings and explicit disk measurements expose the runtime
cost to the student before the next step.

## Consequences
- Real CPU and offline embeddings passed with shape (2, 384); all 465 Harness
  tests passed. Existing Python/package versions and Harness/test/demo source
  hashes were preserved.
- Installation added about 1.110 GB of environment contents, plus 91.6 MB of
  model artifacts and 218.8 MB of pip cache. This footprint is accepted for the
  verified runtime; no smaller alternative was substituted.
- This check does not establish semantic search quality, indexing correctness
  or completion of the assignment's semantic-search requirement.
- Detailed versions, measurements, limitations and reproducible verification
  are in [the runtime evidence](../experiments/milestone6/local-embedding-smoke-2026-11-30/README.md).
