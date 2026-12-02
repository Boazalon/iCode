import hashlib
import json
import math
import socket
from pathlib import Path
from unittest.mock import patch
from time import perf_counter

# Socket guard is an additional check beyond the model's offline-only settings.
with patch.object(socket.socket, 'connect', side_effect=AssertionError('Network disabled')), \
     patch.object(socket.socket, 'connect_ex', side_effect=AssertionError('Network disabled')), \
     patch('socket.create_connection', side_effect=AssertionError('Network disabled')):
    from harness.semantic import LocalEmbedder, SemanticIndex, MODEL_CACHE, MODEL_ID, MODEL_REVISION
    from harness.workspace import Workspace
    start = perf_counter()
    manifest = json.loads(Path('docs/experiments/milestone6/local-embedding-smoke-2026-11-30/model-manifest.json').read_text())
    snapshot = MODEL_CACHE / 'models--sentence-transformers--all-MiniLM-L6-v2' / 'snapshots' / MODEL_REVISION
    verified = []
    for name, expected in manifest['artifacts'].items():
        data = (snapshot / name).read_bytes()
        assert len(data) == expected['bytes']
        assert hashlib.sha256(data).hexdigest() == expected['sha256']
        verified.append(name)
    embedder = LocalEmbedder()
    vector = embedder.encode(['Count unordered selections of k items from n items.'])[0]
    assert len(vector) == 384 and all(math.isfinite(value) for value in vector)
    assert math.isclose(math.hypot(*vector), 1.0, abs_tol=1e-5)
    model_seconds = perf_counter()-start
    cache = Path('demo_workspace/.icode-cache/index.json')
    assert not cache.exists(), 'Smoke test must start without an index'
    index = SemanticIndex(Workspace('demo_workspace'), embedder=embedder)
    fresh = index.refresh()
    assert fresh['indexed_blocks'] > 0 and fresh['embedded_blocks'] > 0
    assert cache.is_file()
    query = 'Where is the number of combinations of k objects from n objects calculated?'
    result = index.search(query)
    assert result['status'] == 'success' and len(result['matches']) == 3
    assert result['refresh']['embedded_blocks'] == 0
    assert result['refresh']['reused_blocks'] == fresh['indexed_blocks']
    assert any('combination' in row['name'].lower() for row in result['matches'])
    for row in result['matches']:
        assert 1 <= row['start_line'] <= row['end_line'] <= len(Path('demo_workspace',row['path']).read_text().splitlines())
    reloaded = SemanticIndex(Workspace('demo_workspace'), embedder=embedder).search(query)
    assert reloaded['status'] == 'success'
    assert reloaded['refresh']['embedded_blocks'] == 0
    assert reloaded['matches'] == result['matches']
    report = {'model_id': MODEL_ID, 'revision': MODEL_REVISION, 'verified_artifacts': verified,
              'embedding_dimension': len(vector), 'embedding_norm': math.hypot(*vector),
              'device': str(next(embedder._model.parameters()).device),
              'network': 'socket connections blocked', 'model_load_and_encode_seconds': model_seconds,
              'initial_refresh': fresh, 'query': query, 'search': result,
              'reopened_cache_matches': True, 'total_seconds': perf_counter()-start}
    Path('../semantic-smoke.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
