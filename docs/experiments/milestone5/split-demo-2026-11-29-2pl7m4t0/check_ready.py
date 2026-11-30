"""Read-only launch precheck; never load dotenv, import demo code or call APIs."""

import hashlib
import json
from pathlib import Path
import sys


RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[3]
sys.path.insert(0, str(ROOT))

from harness.test_integrity import TestBaseline
from harness.workspace import Workspace


def verify_inputs():
    metadata = json.loads((RUN / "experiment.json").read_text())
    assert hashlib.sha256((RUN / "request.txt").read_bytes()).hexdigest() == metadata["request_sha256"], "Prepared request changed."
    expected = metadata["baseline_files_sha256"]
    for name in ("baseline", "workspace"):
        folder = RUN / name
        assert folder.is_dir() and not folder.is_symlink(), "Unsafe prepared directory."
        paths = list(folder.rglob("*"))
        assert not any(path.is_symlink() for path in paths), "Unexpected workspace link."
        files = {path.relative_to(folder).as_posix(): path for path in paths
                 if path.is_file() and "__pycache__" not in path.parts and not path.name.endswith(".pyc")}
        # Check names before reading: an unexpected file, including .env, is
        # rejected without ever reading its contents.
        assert files.keys() == expected.keys(), "Prepared file inventory changed."
        actual = {relative: hashlib.sha256(path.read_bytes()).hexdigest() for relative, path in files.items()}
        assert actual == expected, "Prepared source/tests changed; preserve this experiment and prepare a fresh copy."
    baseline = TestBaseline.capture(Workspace(str(RUN / "baseline")))
    assert baseline.digest == metadata["tests_digest"], "Prepared test baseline changed."
    baseline.verify(RUN / "workspace")
    for relative, digest in json.loads((RUN / "evidence/protected-before.json").read_text()).items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == digest, "Protected repository input changed."
    return metadata, baseline


if __name__ == "__main__":
    metadata, _ = verify_inputs()
    result = metadata["preflight"]
    assert (metadata["status"] == "ready_not_run_with_model" and result is not None
            and result["status"] == "passed" and result["counts"] == {"passed": 30}
            and result["exit_code"] == 0 and result["cleanup_ok"]), "Docker preflight has not passed."
    print("Ready: exact prepared source/tests, protected repository inputs and 30/30 Docker preflight verified.")
