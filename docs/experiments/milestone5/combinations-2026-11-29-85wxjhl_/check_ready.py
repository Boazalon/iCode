"""Read-only launch guard for the frozen pre-feature experiment."""

import hashlib
import json
from pathlib import Path
import sys

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[3]
sys.path.insert(0, str(ROOT))

from harness.test_integrity import TestBaseline
from harness.workspace import Workspace


if __name__ == "__main__":
    metadata = json.loads((RUN / "experiment.json").read_text())
    assert hashlib.sha256((RUN / "request.txt").read_bytes()).hexdigest() == metadata["request_sha256"], "Prepared request changed."
    expected = metadata["prepared_files_sha256"]
    for name in ("baseline", "workspace"):
        folder = RUN / name
        assert folder.is_dir() and not folder.is_symlink(), "Unsafe prepared directory."
        paths = list(folder.rglob("*"))
        assert not any(path.is_symlink() for path in paths), "Unexpected prepared link."
        files = {path.relative_to(folder).as_posix(): path for path in paths
                 if path.is_file() and "__pycache__" not in path.parts and not path.name.endswith(".pyc")}
        # Reject unknown names before reading, including any unexpected .env.
        assert files.keys() == expected.keys(), "Prepared inventory changed; preserve this experiment."
        assert all(hashlib.sha256(path.read_bytes()).hexdigest() == expected[relative]
                   for relative, path in files.items()), "Prepared source or tests changed; use a fresh experiment."
    fixed = TestBaseline.capture(Workspace(str(RUN / "baseline")))
    assert fixed.digest == metadata["tests_digest"], "Visible test baseline changed."
    fixed.verify(RUN / "workspace")
    for relative, digest in json.loads((RUN / "evidence/protected-before.json").read_text()).items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == digest, "Protected repository input changed."
    result = metadata["preflight"]
    assert (result["status"] == "failed" and result["counts"] == {"passed": 31, "failed": 13}
            and result["exit_code"] == 1 and result["cleanup_ok"]), "Expected complete red preflight is missing."
    print("Ready: frozen two-source baseline, unchanged original tests and 44 visible tests; expected red preflight verified.")
