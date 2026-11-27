"""Reproducible behavior checks; generated code runs only inside isolated Docker."""

from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import time
import uuid
from zoneinfo import ZoneInfo


OUTPUT = Path(__file__).resolve().parent
RUN = OUTPUT.parent
REPOSITORY = RUN.parents[3]
IMAGE = "docker.io/library/python@sha256:9aaa474097d094040649f2162a627c0049b408f52138d980916788d80f04802f"
BASELINE = RUN / "baseline.txt"
CANDIDATE = RUN / "full/factorial.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def docker(*args, timeout=15):
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)


def run_case(source, arguments):
    name = "icode-behavior-" + uuid.uuid4().hex
    record = {"source": str(source.relative_to(REPOSITORY)), "arguments": arguments,
              "execution_status": "unverified", "stdout": "", "stderr": "", "exit_code": None,
              "container_removed": False}
    started = time.monotonic()
    created = False
    try:
        creation = docker(
            "create", "--pull=never", "--name", name, "--network", "none", "--user", "65534:65534",
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges=true",
            "--memory", "128m", "--memory-swap", "128m", "--cpus", "0.5", "--pids-limit", "16",
            "--ulimit", "core=0", "--ulimit", "nofile=64:64",
            "--mount", f"type=bind,source={source},target=/app/factorial.py,readonly",
            "--entrypoint", "/usr/bin/env", IMAGE, "-i", "PATH=/usr/local/bin:/usr/bin:/bin",
            "HOME=/tmp", "python", "-I", "-B", "/app/factorial.py", *arguments,
        )
        if creation.returncode:
            record.update(reason="container_create_failed", stderr=creation.stderr)
            return record
        created = True
        configuration = docker("inspect", name)
        configuration.check_returncode()
        config = json.loads(configuration.stdout)[0]
        host = config["HostConfig"]
        assert host["NetworkMode"] == "none" and host["ReadonlyRootfs"]
        assert config["Config"]["User"] == "65534:65534"
        assert "ALL" in host["CapDrop"] and "no-new-privileges=true" in host["SecurityOpt"]
        assert host["Memory"] == host["MemorySwap"] == 128 * 1024 * 1024
        assert host["PidsLimit"] == 16
        assert len(config["Mounts"]) == 1 and not config["Mounts"][0]["RW"]
        assert config["Mounts"][0]["Destination"] == "/app/factorial.py"
        assert config["Config"]["Entrypoint"] == ["/usr/bin/env"]
        assert config["Config"]["Cmd"][:3] == ["-i", "PATH=/usr/local/bin:/usr/bin:/bin", "HOME=/tmp"]
        assert not any(value.startswith(("OPENROUTER_API_KEY=", "RESPAN_API_KEY="))
                       for value in config["Config"]["Env"])
        record["isolation_verified"] = True
        execution = docker("start", "--attach", name, timeout=5)
        record.update(stdout=execution.stdout, stderr=execution.stderr)
        inspected = docker("inspect", "--format", "{{json .State}}", name)
        inspected.check_returncode()
        state = json.loads(inspected.stdout)
        record.update(exit_code=state["ExitCode"], running=state["Running"], oom_killed=state["OOMKilled"])
        if state["Status"] == "exited" and not state["Running"] and not state["OOMKilled"]:
            record["execution_status"] = "completed"
        else:
            record["reason"] = "execution_or_resource_failure"
    except subprocess.TimeoutExpired:
        record["reason"] = "timeout"
    except (OSError, ValueError, KeyError, AssertionError, subprocess.SubprocessError):
        record["reason"] = "execution_or_isolation_check_failed"
    finally:
        if created:
            try:
                removed = docker("rm", "--force", name)
                record["container_removed"] = removed.returncode == 0
            except (OSError, subprocess.SubprocessError):
                pass
            if not record["container_removed"]:
                record.update(execution_status="unverified", reason="cleanup_failed")
        record["elapsed_seconds"] = round(time.monotonic() - started, 4)
    return record


def completed(record):
    return record["execution_status"] == "completed" and record["container_removed"]


def main():
    assert not (OUTPUT / "results.json").exists(), "Do not overwrite existing results"
    assert sha(BASELINE) == "e4ec8c53b9bea06a2f85105f7a85f6aa9fd184a44b4119755765d932b6810883"
    assert sha(CANDIDATE) == "5cff381238dcc93aaaf2a4dc2468a2736a19735801ceb74a781a6b14530c0adb"
    protected = {str(p.relative_to(REPOSITORY)): sha(p)
                 for directory in ("harness", "tests", "demo_workspace", "docs/experiments")
                 for p in (REPOSITORY / directory).rglob("*")
                 if p.is_file() and "__pycache__" not in p.parts and not p.is_relative_to(OUTPUT)}
    (OUTPUT / "protected-file-hashes.json").write_text(json.dumps(protected, indent=2) + "\n")
    inspected = docker("image", "inspect", IMAGE, "--format", "{{.Id}}")
    inspected.check_returncode()
    report = {
        "timestamp": datetime.now(ZoneInfo("Asia/Jerusalem")).isoformat(),
        "source_log": "../full-terminal-qwen-UdJJEJ",
        "respan_trace_id_reference_only": "1b72a62b75cb4863991c32fbe28c6190",
        "image": IMAGE, "image_id": inspected.stdout.strip(), "runner_sha256": sha(Path(__file__)),
        "baseline_sha256": sha(BASELINE), "candidate_sha256": sha(CANDIDATE),
        "isolation": {"network": "none", "user": "65534:65534", "root_filesystem": "read-only",
                      "mounts": "one source file, read-only; no repository, secrets or Docker socket",
                      "cap_drop": "ALL", "no_new_privileges": True, "memory": "128m",
                      "memory_swap": "128m", "cpus": "0.5", "pids_limit": 16,
                      "environment": "env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp",
                      "python_flags": ["-I", "-B"], "execution_timeout_seconds": 5,
                      "pull_policy": "never"},
        "route_checks": [], "legacy_checks": [], "status": "running",
    }

    def save():
        (OUTPUT / "results.json").write_text(json.dumps(report, indent=2, ensure_ascii=True) + "\n")

    save()
    cases = [("4", "Possible routes: 24\n"), ("3", "Possible routes: 6\n"),
             ("0", "Possible routes: 1\n"), ("6", "Possible routes: 720\n")]
    route = [("route_" + n, ["route-count", n], 0, out, "") for n, out in cases]
    usage = "Usage: factorial.py route-count <non-negative integer>\n"
    route += [("negative", ["route-count", "-1"], 1, "", "Argument must be non-negative\n"),
              ("string", ["route-count", "abc"], 1, "", "Argument must be an integer\n"),
              ("decimal", ["route-count", "3.5"], 1, "", "Argument must be an integer\n"),
              ("missing", ["route-count"], 1, "", usage),
              ("extra", ["route-count", "4", "extra"], 1, "", usage)]
    for label, args, code, out, err in route:
        result = run_case(CANDIDATE, args)
        passed = completed(result) and (result["exit_code"], result["stdout"], result["stderr"]) == (code, out, err)
        report["route_checks"].append({"case": label, "passed": passed,
                                       "expected": {"exit_code": code, "stdout": out, "stderr": err},
                                       "actual": result})
        save()
        print(label, "PASS" if passed else "FAIL", flush=True)
    legacy = [["5"], ["0"], ["6"], ["--verbose", "5"], ["5", "--verbose"], ["+5"],
              ["-3"], ["abc"], ["3.5"], [], ["5", "extra"], ["--verbose"]]
    for args in legacy:
        before, after = run_case(BASELINE, args), run_case(CANDIDATE, args)
        passed = (completed(before) and completed(after)
                  and all(before[key] == after[key] for key in ("stdout", "stderr", "exit_code")))
        report["legacy_checks"].append({"arguments": args, "passed": passed,
                                        "baseline": before, "candidate": after})
        save()
        print("legacy", args, "PASS" if passed else "FAIL", flush=True)
    changed = [name for name, digest in protected.items()
               if not (REPOSITORY / name).is_file() or sha(REPOSITORY / name) != digest]
    report["integrity"] = {"protected_files_checked": len(protected), "changed_files": changed}
    checks = report["route_checks"] + report["legacy_checks"]
    report["summary"] = {"checks": len(checks), "passed": sum(check["passed"] for check in checks),
                          "docker_executions": len(route) + 2 * len(legacy)}
    report["status"] = "passed" if all(check["passed"] for check in checks) and not changed else "failed"
    save()
    summary = (f"Status: {report['status']}\nChecks passed: {report['summary']['passed']}/{len(checks)}\n"
               f"Route checks: {len(route)}\nLegacy comparisons: {len(legacy)}\n"
               f"Docker executions: {report['summary']['docker_executions']}\n"
               f"Protected files unchanged: {not changed}\n"
               "Network disabled; environment cleared; generated code executed only inside Docker.\n"
               "No model/tracing API calls; no source edits, commit or push.\n")
    (OUTPUT / "summary.txt").write_text(summary)
    print(summary, flush=True)
    raise SystemExit(0 if report["status"] == "passed" else 1)


if __name__ == "__main__":
    main()
