# Local CPU embedding feasibility verification

Date: 2026-11-30. Starting revision: `3d0ec86`.

The student approved the design and authorized dependency installation, model
download and local CPU verification only. No semantic index or search tool is
implemented. No OpenRouter request, commit or push was performed.

## Environment and dependencies

- Existing `.venv`, CPython **3.14.7**, regular GIL build, macOS **27.0.1**, ARM64.
- `sentence-transformers==6.3.0`, `torch==2.15.0`, `transformers==5.24.1`.
- NumPy 2.5.5, SciPy 1.18.1, scikit-learn 1.9.1, tokenizers 0.23.3,
  safetensors 0.8.0 and huggingface-hub 2.5.0.
- 44 distributions added, all from wheels. Python and all seven previously
  installed distribution versions remained unchanged. `pip check` reported
  `No broken requirements found.`
- Optional direct dependencies: [`requirements-semantic.txt`](../../../../requirements-semantic.txt).
  The complete installed version snapshot is [installed-packages.txt](installed-packages.txt).

Installation was resolved first using exact constraints for the existing
packages, then the resolved versions were installed into the existing `.venv`.
The install took **53.42 seconds**, including package transfers. Resolution and
installation reports/logs remain in ignored `.icode-cache/m6-smoke/`.
The initial restricted attempt could not resolve PyPI DNS; the authorized
network-enabled retry succeeded. This was an execution-environment restriction,
not a package compatibility failure.

## Model and real inference

Model: `sentence-transformers/all-MiniLM-L6-v2`.
Revision: `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`.

Only the ten tokenizer/config/pooling/Safetensors files needed for this model
were downloaded. [model-manifest.json](model-manifest.json) records each artifact's
byte count and SHA-256. No remote Python code was trusted. The example code was
inert input text: it was never imported or executed.

Both phases encoded one English sentence and one Python function using explicit
`device="cpu"`. Each returned a finite, nonzero 384-dimensional float32 vector:
batch shape **(2, 384)**. The two inputs produced different vectors; normalization
was checked with tolerance 1e-5.

| Measurement | Initial process | Fresh offline process |
| --- | ---: | ---: |
| Library import | 36.233 s | 4.484 s |
| Model download and metadata request | 5.261 s | none |
| Model load after imports | 0.223 s | 0.164 s |
| Encode both inputs | 0.090 s | 0.242 s |

These are single observations, not a latency benchmark. The first import can
include filesystem and library initialization; its duration must not be hidden
inside the much smaller model-load figure. Offline import plus model load took
**4.648 seconds**. Full subprocess times, including startup and checks, were
42.811 seconds initially and 5.649 seconds offline.

## Verification without network

The second phase ran in a **new process**, with macOS `sandbox-exec` policy
`(version 1)(allow default)(deny network*)`. A loopback connection probe failed
with **EPERM (1)**, proving the OS network restriction was active. The library
also used `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` and
`local_files_only=True`. A Python audit hook rejected and counted subsequent
network attempts; it observed **zero**. Native library networking was covered
by the OS restriction.

The cached model was resolved by model ID plus pinned revision, not by retaining
the initially loaded object. Both offline vectors matched the initial vectors
within rtol=1e-5/atol=1e-6 and also had identical raw-byte SHA-256:
`f15496f9456ed8d5b12dee6f2b8e6c2d9fab904e99869eca3ccca94f41391a80`.

[download.json](download.json) and [offline.json](offline.json) contain the
machine-readable measurements. Network-attempt counting was enabled only in
the offline phase; the initial phase's zero counter is not evidence of network
isolation. Its download intentionally used the network.

The upstream macOS distributed-output notice and deprecated dimension-accessor
warning were nonfatal; distributed processing was not used. No library or Python
version was replaced in response to an error.

## Disk usage and Git exclusion

| Item | Logical bytes | Decimal size |
| --- | ---: | ---: |
| `.venv` before | 15,343,650 | 15.3 MB |
| `.venv` after | 1,125,049,896 | 1.125 GB |
| Added environment contents | 1,109,706,246 | 1.110 GB |
| Model artifacts | 91,567,913 | 91.6 MB |
| Hugging Face cache, including bookkeeping | 91,611,108 | 91.6 MB |
| pip cache | 218,750,107 | 218.8 MB |

Sizes are sums of file lengths; symlinks are not counted twice. Allocated disk
blocks are recorded separately in [environment.json](environment.json), including
1,192,632,320 additional allocated bytes for `.venv`.

All model/package caches and temporary vectors are under repository-local
`.icode-cache/`, newly excluded in `.gitignore`. `.venv/` was already excluded.
`git check-ignore` verified both exclusions, and `git ls-files .icode-cache .venv`
returned no tracked files. Model files are not included in this evidence folder.

## Harness regression and source integrity

**465/465 passed**, zero failures/errors/skips, in **5.908 seconds**.
dotenv loading was disabled and real `requests` HTTP was blocked. Provider,
Respan and Docker behavior was mocked, as in the previous Harness regression;
this is not a live Docker or provider integration result.

[harness-tests.json](harness-tests.json) and [harness-tests.txt](harness-tests.txt)
record the actual run. [source-sha256.json](source-sha256.json) records matching
before/after hashes for every Python source in `harness/`, `tests/` and
`demo_workspace/`. Existing experiment baselines/evidence were not modified.

## Reproduction

Run from the repository root using the existing Python 3.14 virtual environment.
Keep credentials out of the child environment; the recorded processes inherited
only PATH, HOME, TMPDIR, LANG, LC_ALL and optional certificate settings. No `.env`
was read. Installation/download require network; offline verification does not.

```sh
.venv/bin/python -m pip install --only-binary=:all: -r requirements-semantic.txt
.venv/bin/python -B docs/experiments/milestone6/local-embedding-smoke-2026-11-30/check_embeddings.py download
sandbox-exec -p '(version 1)(allow default)(deny network*)' \
  .venv/bin/python -B docs/experiments/milestone6/local-embedding-smoke-2026-11-30/check_embeddings.py offline
```

The first command specifies the direct dependencies; the installed snapshot
provides the exact transitive versions used in this experiment. The smoke script
overwrites its own measurements, so use a fresh evidence destination/copy for
future experiments once preserving this run. `sandbox-exec` must be allowed by
the parent execution environment; nested sandbox setup initially required an
execution permission adjustment here.

This confirms local loading, CPU inference, offline reuse and Harness regression.
Search relevance, chunking, index refresh and tool integration remain untested
and unimplemented.
