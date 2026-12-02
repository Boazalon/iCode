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
