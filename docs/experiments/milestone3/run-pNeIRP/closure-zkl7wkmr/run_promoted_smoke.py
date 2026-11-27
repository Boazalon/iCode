"""Verify the exact promoted demo using the previously recorded Docker isolation."""

import hashlib
import importlib.util
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
RUN = OUT.parent
SPEC = importlib.util.spec_from_file_location("recorded_docker_checks", RUN / "behavior-docker-ho1mk056/run_checks.py")
checks = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checks)
target = checks.REPOSITORY / "demo_workspace/factorial.py"
expected_hash = "5cff381238dcc93aaaf2a4dc2468a2736a19735801ceb74a781a6b14530c0adb"
assert hashlib.sha256(target.read_bytes()).hexdigest() == expected_hash
assert not (OUT / "promoted-smoke.json").exists(), "Do not overwrite previous evidence"
historical = json.loads((RUN / "behavior-docker-ho1mk056/results.json").read_text())
verbose = next(row["baseline"] for row in historical["legacy_checks"] if row["arguments"] == ["--verbose", "5"])
cases = [(["route-count", "4"], 0, "Possible routes: 24\n", ""),
         (["route-count", "0"], 0, "Possible routes: 1\n", ""),
         (["--verbose", "5"], verbose["exit_code"], verbose["stdout"], verbose["stderr"]),
         (["+5"], 0, "120\n", "")]
report = {"target": "demo_workspace/factorial.py", "sha256": expected_hash,
          "image": checks.IMAGE, "checks": []}
for arguments, code, stdout, stderr in cases:
    result = checks.run_case(target, arguments)
    passed = checks.completed(result) and (result["exit_code"], result["stdout"], result["stderr"]) == (code, stdout, stderr)
    report["checks"].append({"arguments": arguments, "passed": passed, "actual": result})
    print(arguments, "PASS" if passed else "FAIL", flush=True)
report["source_unchanged"] = hashlib.sha256(target.read_bytes()).hexdigest() == expected_hash
report["status"] = "passed" if report["source_unchanged"] and all(c["passed"] for c in report["checks"]) else "failed"
(OUT / "promoted-smoke.json").write_text(json.dumps(report, indent=2) + "\n")
raise SystemExit(0 if report["status"] == "passed" else 1)
