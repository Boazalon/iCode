"""Download once, then verify real CPU embeddings in a network-denied process.

Run from the repository root. The offline phase must run under an OS network
deny policy; its loopback probe requires EPERM/EACCES, not connection refusal.
No demo code is imported or executed. All caches stay in .icode-cache/.
"""

import argparse
import errno
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import socket
import sys
from time import perf_counter


ROOT = Path.cwd()
CACHE = ROOT / ".icode-cache"
SCRATCH = CACHE / "m6-smoke"
EVIDENCE = ROOT / "docs/experiments/milestone6/local-embedding-smoke-2026-11-30"
MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
INPUTS = [
    "Calculate the number of ways to choose items without considering order.",
    "def multiply(a, b):\n    return a * b\n",
]


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("download", "offline"))
    args = parser.parse_args()
    offline = args.phase == "offline"
    SCRATCH.mkdir(parents=True, exist_ok=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    os.environ.update(
        HF_HOME=str(CACHE / "huggingface"),
        HF_HUB_CACHE=str(CACHE / "huggingface/hub"),
        HF_HUB_DISABLE_TELEMETRY="1",
        HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
        TORCH_HOME=str(CACHE / "torch"),
        XDG_CACHE_HOME=str(CACHE / "xdg"),
        TOKENIZERS_PARALLELISM="false",
        PYTHON_DOTENV_DISABLED="1",
    )
    network_attempts = []
    probe_errno = None
    if offline:
        os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
        try:
            with socket.create_connection(("127.0.0.1", 9), timeout=1):
                raise AssertionError("Network deny policy is not active")
        except OSError as error:
            probe_errno = error.errno
            assert probe_errno in (errno.EPERM, errno.EACCES), probe_errno

        def deny_network(event, arguments):
            if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
                network_attempts.append(event)
                raise AssertionError("Unexpected network attempt during offline inference")

        sys.addaudithook(deny_network)

    import_start = perf_counter()
    import numpy as np
    import torch
    from huggingface_hub import HfApi, snapshot_download
    from sentence_transformers import SentenceTransformer
    import_seconds = perf_counter() - import_start
    manifest_path = SCRATCH / "model-manifest.json"
    download_seconds = None
    if not offline:
        download_start = perf_counter()
        revision = HfApi(token=False).model_info(MODEL_ID).sha
        snapshot = Path(snapshot_download(
            MODEL_ID, revision=revision, token=False,
            cache_dir=str(CACHE / "huggingface/hub"),
            allow_patterns=[
                "modules.json", "config.json", "config_sentence_transformers.json",
                "sentence_bert_config.json", "tokenizer.json", "tokenizer_config.json",
                "special_tokens_map.json", "vocab.txt", "1_Pooling/config.json",
                "model.safetensors",
            ],
        ))
        download_seconds = perf_counter() - download_start
        artifacts = {}
        for path in sorted(snapshot.rglob("*")):
            if path.is_file():
                artifacts[path.relative_to(snapshot).as_posix()] = {
                    "bytes": path.stat().st_size,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
        write_json(manifest_path, {"model_id": MODEL_ID, "revision": revision,
                                   "artifacts": artifacts})
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    load_start = perf_counter()
    model = SentenceTransformer(
        MODEL_ID, revision=manifest["revision"], device="cpu",
        cache_folder=str(CACHE / "huggingface/hub"),
        local_files_only=True, trust_remote_code=False, token=False,
        model_kwargs={"use_safetensors": True},
    )
    load_seconds = perf_counter() - load_start
    assert next(model.parameters()).device.type == "cpu"
    encode_start = perf_counter()
    vectors = model.encode(INPUTS, convert_to_numpy=True,
                           normalize_embeddings=True, show_progress_bar=False)
    encode_seconds = perf_counter() - encode_start
    assert vectors.shape == (2, 384), vectors.shape
    assert model.get_sentence_embedding_dimension() == 384
    assert np.isfinite(vectors).all()
    assert np.all(np.linalg.norm(vectors, axis=1) > 0)
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
    assert not np.allclose(vectors[0], vectors[1])
    previous_vectors = SCRATCH / "download-vectors.npy"
    if offline:
        np.testing.assert_allclose(vectors, np.load(previous_vectors, allow_pickle=False),
                                   rtol=1e-5, atol=1e-6)
        assert not network_attempts, network_attempts
    else:
        np.save(previous_vectors, vectors, allow_pickle=False)
    result = {
        "phase": args.phase, "status": "passed", "python": platform.python_version(),
        "machine": platform.machine(), "macos": platform.mac_ver()[0],
        "device": str(next(model.parameters()).device), "model_id": MODEL_ID,
        "revision": manifest["revision"], "inputs": INPUTS,
        "shape": list(vectors.shape), "dtype": str(vectors.dtype),
        "norms": np.linalg.norm(vectors, axis=1).tolist(),
        "vectors_sha256": hashlib.sha256(vectors.tobytes()).hexdigest(),
        "import_seconds": import_seconds, "download_seconds": download_seconds,
        "load_seconds": load_seconds, "encode_seconds": encode_seconds,
        "os_network_denied": offline, "network_probe_errno": probe_errno,
        "python_network_attempts_during_inference": len(network_attempts),
        "matches_download_phase_vectors": True if offline else None,
        "versions": {name: importlib.metadata.version(name) for name in (
            "sentence-transformers", "torch", "transformers", "tokenizers", "numpy",
            "scipy", "scikit-learn", "safetensors", "huggingface-hub")},
        "torch_threads": torch.get_num_threads(),
    }
    write_json(EVIDENCE / (args.phase + ".json"), result)
    if not offline:
        write_json(EVIDENCE / "model-manifest.json", manifest)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
