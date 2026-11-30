"""Real-model stage-two validation on inert fixtures in a disposable workspace.

Run from the repository root under an OS network-deny policy. No demo program
or fixture code executes, and this is not the four-question search experiment.
"""

import errno
import hashlib
import json
import math
import os
from pathlib import Path
import socket
import sys
import tempfile
from time import perf_counter


def main():
    root = Path.cwd()
    sys.path.insert(0, str(root))
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
                      HF_HOME=str(root / ".icode-cache/huggingface"),
                      TORCH_HOME=str(root / ".icode-cache/torch"),
                      XDG_CACHE_HOME=str(root / ".icode-cache/xdg"),
                      PYTHON_DOTENV_DISABLED="1", TOKENIZERS_PARALLELISM="false")
    try:
        with socket.create_connection(("127.0.0.1", 9), timeout=1):
            raise AssertionError("Network deny policy is missing")
    except OSError as error:
        assert error.errno in (errno.EPERM, errno.EACCES), error.errno
        probe_errno = error.errno
    attempts = []

    def deny_network(event, arguments):
        if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
            attempts.append(event)
            raise AssertionError("Unexpected network access")

    sys.addaudithook(deny_network)
    from harness.semantic import LocalEmbedder, SemanticIndex, MAX_CHUNK_LINES
    from harness.workspace import Workspace

    class CountingEmbedder(LocalEmbedder):
        def __init__(self):
            super().__init__()
            self.encoded_blocks = 0

        def encode(self, texts):
            self.encoded_blocks += len(texts)
            assert all("private-sentinel" not in text for text in texts)
            return super().encode(texts)

    start = perf_counter()
    with tempfile.TemporaryDirectory(dir=root / ".icode-cache", prefix="index-check-") as temporary:
        workspace = Path(temporary)
        (workspace / "math.py").write_text(
            'def multiply(a, b):\n    """Multiply two numbers."""\n    return a * b\n\n'
            'def subtract(a, b):\n    return a - b\n\n'
            'def many_steps():\n' + ''.join(f'    value_{i} = {i}\n' for i in range(90))
        )
        (workspace / "unchanged.py").write_text('def square(n):\n    return n * n\n')
        (workspace / "redacted.py").write_text('def example():\n    password = "private-sentinel"\n    return 1\n')
        (workspace / "oversized.py").write_text('value = "' + 'word ' * 800 + '"\n')
        embedder = CountingEmbedder()
        index = SemanticIndex(Workspace(str(workspace)), embedder=embedder)
        assert embedder._model is None
        initial = index.refresh()
        assert initial["embedded_blocks"] > 3
        assert initial["skipped_blocks"] == 1 and initial["truncated"]
        first_document = json.loads((workspace / ".icode-cache/index.json").read_text())
        for path, record in first_document["files"].items():
            source_lines = (workspace / path).read_text().splitlines()
            for block in record["blocks"]:
                assert 1 <= block["start_line"] <= block["end_line"] <= len(source_lines)
                assert block["end_line"] - block["start_line"] < MAX_CHUNK_LINES
                assert len(block["vector"]) == 384
                assert math.isclose(math.hypot(*block["vector"]), 1, abs_tol=1e-6)
        fresh = CountingEmbedder()
        fresh_index = SemanticIndex(Workspace(str(workspace)), embedder=fresh)
        reused = fresh_index.refresh()
        assert fresh._model is None and fresh.encoded_blocks == 0
        assert reused["embedded_blocks"] == 0
        assert reused["reused_blocks"] == initial["embedded_blocks"]
        assert json.loads((workspace / ".icode-cache/index.json").read_text()) == first_document

        (workspace / "math.py").write_text('\n\n' + (workspace / "math.py").read_text())
        (workspace / "added.py").write_text('def identity(value):\n    return value\n')
        (workspace / "oversized.py").unlink()
        changed = index.refresh()
        current = json.loads((workspace / ".icode-cache/index.json").read_text())
        assert changed["embedded_blocks"] > 0 and changed["reused_blocks"] == 2
        assert not changed["truncated"]
        assert current["files"]["math.py"]["blocks"][0]["start_line"] == 3
        assert "added.py" in current["files"] and "oversized.py" not in current["files"]
        assert current["files"]["unchanged.py"] == first_document["files"]["unchanged.py"]
        result = index.search("multiply two numbers")
        assert result["status"] == "success" and len(result["matches"]) == 3
        assert len({(row["path"], row["start_line"], row["end_line"])
                    for row in result["matches"]}) == 3
        assert result["refresh"]["embedded_blocks"] == 0
        (workspace / "added.py").unlink()
        deleted = index.refresh()
        assert "added.py" not in json.loads((workspace / ".icode-cache/index.json").read_text())["files"]
        assert deleted["embedded_blocks"] == 0
        report = {
            "status": "passed", "python": sys.version.split()[0],
            "model": embedder.signature, "device": str(next(embedder._model.parameters()).device),
            "os_network_denied": True, "probe_errno": probe_errno,
            "network_attempts_after_probe": len(attempts), "seconds": perf_counter() - start,
            "lazy_construction": True, "unchanged_refresh_without_loading_model": True,
            "all_vectors_dimension": 384, "all_vectors_normalized": True,
            "exact_cached_vectors_preserved": True,
            "initial_refresh": initial, "unchanged_refresh": reused,
            "add_edit_refresh": changed, "delete_refresh": deleted,
            "single_synthetic_lookup": result,
        }
        assert not attempts
    destination = root / "docs/experiments/milestone6/semantic-index-2026-11-30/real-model.json"
    assert not destination.exists(), "Preserve previous evidence; use a separately named run"
    destination.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
