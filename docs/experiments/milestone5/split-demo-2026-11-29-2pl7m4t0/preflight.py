"""Record one real isolated baseline test attempt; no model or tracing requests."""

from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

from check_ready import RUN, verify_inputs
from harness.docker_test_runner import run_demo_tests
from harness.workspace import Workspace


if __name__ == "__main__":
    metadata, baseline = verify_inputs()
    os.umask(0o022)
    with patch("requests.sessions.Session.send", side_effect=AssertionError("Network disabled for preparation")):
        result = run_demo_tests(Workspace(str(RUN / "workspace")), test_baseline=baseline)
    descriptor, filename = tempfile.mkstemp(prefix="preflight-", suffix=".json", dir=RUN / "evidence")
    with os.fdopen(descriptor, "w") as output:
        json.dump(asdict(result), output, indent=2)
        output.write("\n")
    saved = Path(filename)
    saved.with_suffix(".stdout.txt").write_text(result.stdout)
    saved.with_suffix(".stderr.txt").write_text(result.stderr)
    verify_inputs()
    summary = {"result_file": saved.relative_to(RUN).as_posix(), "status": result.status,
               "reason": result.reason, "counts": result.counts,
               "exit_code": result.exit_code, "cleanup_ok": result.cleanup_ok}
    metadata.setdefault("preflight_attempts", []).append(summary)
    metadata["preflight"] = summary
    passed = result.status == "passed" and result.counts == {"passed": 30} and result.exit_code == 0 and result.cleanup_ok
    metadata["status"] = "ready_not_run_with_model" if passed else "prepared_preflight_unverified"
    (RUN / "experiment.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print("Saved:", saved.relative_to(RUN))
    print("Docker result:", result.status, result.reason, result.counts, "exit_code=", result.exit_code,
          "cleanup_ok=", result.cleanup_ok)
    raise SystemExit(0 if passed else 1)
