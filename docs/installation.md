# Installation from a fresh checkout

The base CLI requires Python 3.10+ syntax and Git. The complete installation,
including local semantic search, was verified with **CPython 3.14.7 on Mac ARM64**
at commit `6f2191151ac2011ed687db929194784e485fcff2`; see the
[2026-12-02 fresh-install record](verification/fresh-install-2026-12-02/README.md).
Other platforms/Python versions were not independently validated. Keep the
existing Python 3.14 environment when updating this project. Docker is required
for running generated demo code/tests; a venv or `python -I` alone does not
isolate untrusted execution.

## Python environment

Run from the repository root:

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements-semantic.txt \
  -c docs/experiments/milestone6/local-embedding-smoke-2026-11-30/installed-packages.txt
.venv/bin/python -m pip check
```

`requirements-semantic.txt` includes the base `requirements.txt`, plus the
verified Sentence Transformers and PyTorch versions. The constraint snapshot
fixes the transitive package versions used for verification. Fresh-install
validation used a separate temporary environment and preserved the existing
project environment and Python. For base-only
use, install `requirements.txt`; nonsemantic tools work without ML dependencies.
The separate base-only installation route was not independently retested.

## One-time local model preparation

This step needs network access to download public model artifacts from Hugging
Face. It does not call an inference service or OpenRouter, and needs no token.
It writes only the ignored model/cache directory, never experiment evidence.

```sh
HF_HOME="$PWD/.icode-cache/huggingface" \
HF_HUB_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 \
.venv/bin/python -B - <<'PY'
import hashlib
import json
from pathlib import Path
from huggingface_hub import snapshot_download
from harness.semantic import MODEL_CACHE, MODEL_ID, MODEL_REVISION

manifest = json.loads(Path(
    'docs/experiments/milestone6/local-embedding-smoke-2026-11-30/model-manifest.json'
).read_text())
assert (manifest['model_id'], manifest['revision']) == (MODEL_ID, MODEL_REVISION)
snapshot = Path(snapshot_download(
    MODEL_ID, revision=MODEL_REVISION, cache_dir=str(MODEL_CACHE), token=False,
    allow_patterns=list(manifest['artifacts']),
))
for name, expected in manifest['artifacts'].items():
    assert hashlib.sha256((snapshot / name).read_bytes()).hexdigest() == expected['sha256']
print('Pinned model artifacts are available locally and their hashes match.')
PY
```

Subsequent semantic operations load this exact local snapshot on CPU with
offline-only settings. Missing artifacts produce a controlled error; the tool
never downloads a model automatically. Weights, tokenizer artifacts, index JSON
and package caches must stay under ignored `.icode-cache/` or `.venv/`.

Historical experiment scripts write measurements to their original evidence
destinations. Do not use them as installation commands or rerun the accepted
four-question experiment. The pinned preparation command above preserves all
accepted measurements and definitions.

## Offline checks

Check CLI setup without reading `.env` or contacting a provider:

```sh
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B -m harness.cli --help
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B - <<'PY'
import unittest
from unittest.mock import patch
with patch('dotenv.load_dotenv'), patch('requests.sessions.Session.send', side_effect=AssertionError('Network disabled')):
    result = unittest.TextTestRunner().run(unittest.defaultTestLoader.discover('tests'))
raise SystemExit(not result.wasSuccessful())
PY
```

The Harness suite mocks provider/Respan/Docker responses. It does not send model
requests or rerun the four-question experiment. Semantic dependencies and weights
remain lazy during ordinary tool use; focused tests use fake embeddings.

## Offline semantic smoke test

After preparing the optional dependencies and pinned model above, run this from
the repository root. It uses the existing `SemanticIndex` API with real local CPU
embeddings, blocks socket connections and never imports or executes demo code.
Only the five demo Python sources/tests are copied into a new ignored scratch
workspace; the main demo, its existing index and all historical evidence stay
unchanged. Each invocation creates a separate scratch directory retained under
`.icode-cache/`; it does not overwrite a previous run or save an evidence report.

```sh
HF_HOME="$PWD/.icode-cache/huggingface" \
PYTHON_DOTENV_DISABLED=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
HF_HUB_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 \
.venv/bin/python -B - <<'PY'
import json
import socket
import tempfile
from pathlib import Path
from shutil import copyfile
from unittest.mock import patch
from harness.semantic import SemanticIndex
from harness.workspace import Workspace

cache = Path('.icode-cache')
cache.mkdir(exist_ok=True)
scratch = Path(tempfile.mkdtemp(prefix='semantic-smoke-', dir=cache))
for relative in ('calculator.py', 'factorial.py', 'tests/__init__.py',
                 'tests/test_factorial.py', 'tests/test_combinations.py'):
    target = scratch / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    copyfile(Path('demo_workspace') / relative, target)

with patch.object(socket.socket, 'connect', side_effect=AssertionError('Network disabled')), \
     patch.object(socket.socket, 'connect_ex', side_effect=AssertionError('Network disabled')), \
     patch('socket.create_connection', side_effect=AssertionError('Network disabled')):
    index = SemanticIndex(Workspace(str(scratch)))
    initial = index.refresh()
    assert initial['indexed_blocks'] > 0
    assert initial['embedded_blocks'] == initial['indexed_blocks']
    assert not initial['truncated'] and initial['skipped_files'] == 0
    assert initial['skipped_blocks'] == 0
    query = 'Where is the number of combinations of k objects from n objects calculated?'
    result = index.search(query)
    assert result['status'] == 'success' and len(result['matches']) == 3
    assert any(row['path'] == 'calculator.py' and row['name'] == 'combinations'
               for row in result['matches'])
    assert result['refresh']['embedded_blocks'] == 0
    assert result['refresh']['reused_blocks'] == initial['indexed_blocks']
    for row in result['matches']:
        lines = (scratch / row['path']).read_text().splitlines()
        assert 1 <= row['start_line'] <= row['end_line'] <= len(lines)
    reopened = SemanticIndex(Workspace(str(scratch)), embedder=index.embedder)
    repeated = reopened.search(query)
    assert repeated['matches'] == result['matches']
    assert repeated['refresh']['embedded_blocks'] == 0
    print(json.dumps({'status': 'passed', 'initial': initial,
                      'search': result, 'reopened_cache_matches': True}, indent=2))
PY
```

The pinned demo currently indexes 5 files/76 blocks; subsequent search reuses all
76 vectors. The independent smoke query checks operational loading/search/cache
behavior. It neither repeats nor rescores the frozen four-question comparison.
Missing local dependencies or artifacts are setup errors, not a reason to rerun
historical launchers or enable an automatic download. See the
[index design](decisions/017-semantic-index-and-refresh.md).

## Isolated demo tests

Start Docker. The runner requires the preloaded pinned Python image below; it
never pulls an image implicitly. A fresh installation can prepare it once:

```sh
docker pull docker.io/library/python@sha256:9aaa474097d094040649f2162a627c0049b408f52138d980916788d80f04802f
```

Then run the existing fixed full demo suite through the isolated runner:

```sh
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B - <<'PY'
from harness.docker_test_runner import run_demo_tests
from harness.workspace import Workspace
result = run_demo_tests(Workspace('demo_workspace'))
print(result.status, result.counts, result.reason)
assert result.status == 'passed' and result.counts == {'passed': 44}
assert result.cleanup_ok
PY
```

The runner enforces no network/secrets, a non-root user, read-only source/root,
fixed resource limits, a 15-second suite timeout and disposable cleanup. It does
not modify demo files or frozen baselines.

## Provider use is separate

Configure the example settings from `.env.example` with your own local values
only when explicitly running a model task. The ordinary CLI request path contacts
OpenRouter; the optional Respan key enables trace export. Never put credentials
in Git, experiment artifacts or videos. No provider request is needed for the
installation and offline checks above.

The CLI requires an explicit `--model`; it does not choose a default model from
the example `OPENROUTER_MODEL` setting. If using that variable in a shell command,
set it in that shell and pass `--model "$OPENROUTER_MODEL"` explicitly.

For a new live session, create the disposable copy shown in the
[README usage example](../README.md#usage). Replace `/path/to/disposable-demo`
below with that selected copy, outside all frozen experiment/evidence folders.
These are existing launch modes, not offline checks:

```sh
.venv/bin/python -B -m harness.cli --mode tools --model PROVIDER/MODEL --workspace /path/to/disposable-demo --max-model-calls 3
.venv/bin/python -B -m harness.cli --mode diff --model PROVIDER/MODEL --workspace /path/to/disposable-demo --diagnostics
.venv/bin/python -B -m harness.cli --mode whole-file --model PROVIDER/MODEL --workspace /path/to/disposable-demo
```

Choose one mode for the task; do not run all three to verify installation.
`whole-file` is the default and creates/replaces `factorial.py` without the
tools-mode approval/test lifecycle. `diff` requires that file to exist and asks
for patch approval. `--diagnostics` is limited to these two legacy modes.
Only tools mode protects visible tests and automatically runs the isolated suite
after a successful write. Select a non-sensitive demo workspace, never the repo
root or an ancestor of the held-out acceptance test. See the
[mode comparison](architecture.md#editing-and-verification-boundaries).

In tools mode, an explicitly recognized unavailable model, tools endpoint or
provider error keeps `Stop reason: api_error` and prints a safe explanation plus
`--model PROVIDER/MODEL` guidance. Select another tool-capable ID explicitly to
try again. Unrecognized errors receive a generic explanation; raw provider text
is not displayed. No retry or model substitution occurs automatically. This
conditional path is verified with offline HTTP mocks, not a new live run; see
[ADR 021](decisions/021-safe-model-error-guidance.md).

## Optional Budget Guard and preserved experiments

For a separately authorized real task, select tools mode and a disposable copy
of the demo, then use a positive finite reported-cost threshold:

```sh
.venv/bin/python -B -m harness.cli --mode tools --model deepseek/deepseek-v3.2 --workspace /path/to/disposable-demo --max-model-calls 3 --max-cost-usd 0.0001
```

This is a live example, not a verification command. Configure credentials locally
and check the course balance before/after an experiment. The flag is optional,
off by default, and rejected in legacy edit modes. Cost is learned after a call;
the next request can be blocked, but the last call can exceed the threshold.
See [ADR 020](decisions/020-reported-cost-budget-guard.md) for precise stop priority,
partial costs and compatibility. The model-call limit remains independently active.

The completed Budget Guard demonstration's one-use launcher safely loads only
the required credentials, supplies its frozen request and captures filtered
output. It has already been used: do not delete its log or repeat the command.
To inspect that evidence offline, from the repository root:

```sh
cat docs/experiments/budget-guard/demo-2026-12-01/terminal.redacted.txt
cat docs/experiments/milestone7/model-comparison-2026-12-01/evaluation-console.txt
```

The closed comparison's observer/settings retain their original Harness hashes.
They intentionally refuse a new run against the post-comparison Budget Guard
implementation. Preserve their result directories, initial manifests and hidden
acceptance test; do not update the hashes to make a retry look like an old trial.
All examples needed for normal CLI startup remain available without invoking
the historical experiment launchers. Final video/packaging work is tracked in
[the Exercise 1 checklist](submission-exercise1.md).
