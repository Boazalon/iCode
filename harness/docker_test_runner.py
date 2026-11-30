"""Disposable Docker verification of a non-sensitive demo workspace.

No model calls, tool-loop integration or host execution of workspace code.
"""

from collections import Counter
from dataclasses import dataclass, field
import hashlib
import io
import json
import math
import os
from pathlib import Path
import selectors
import stat
import subprocess
import tarfile
import tempfile
from time import monotonic
from uuid import uuid4

from harness.test_runner import report_exit_code
from harness.test_integrity import TestBaseline, TestIntegrityError, is_test_path
from harness.workspace import Workspace


# Reuse the exact image and restrictions verified in the M2/M3 experiments.
PYTHON_IMAGE = "docker.io/library/python@sha256:9aaa474097d094040649f2162a627c0049b408f52138d980916788d80f04802f"
TEST_COMMAND = (
    "python", "-I", "-B", "/collector/test_runner.py",
    "--start-directory", "/demo/tests", "--top-level-directory", "/demo",
    "--report", "/tmp/report.json",
)
OUTPUT_LIMIT = 64 * 1024
DEFAULT_TIMEOUT = 15
REPORT_LIMIT = 1024 * 1024
SNAPSHOT_LIMIT = 8 * 1024 * 1024
SNAPSHOT_FILES = 512
_EXCLUDED_DIRS = {"__pycache__", "node_modules", "venv", "env", "site-packages", "build", "dist", "out", "output"}
_OUTCOMES = {"incomplete": 0, "passed": 1, "expected_failure": 2, "skipped": 3,
             "unexpected_success": 4, "failed": 5, "error": 6}
_ISSUE_OUTCOMES = {"failure": "failed", "error": "error", "skipped": "skipped",
                   "expected_failure": "expected_failure", "unexpected_success": "unexpected_success"}


@dataclass
class DockerTestResult:
    status: str = "unverified"
    reason: str | None = None
    command: tuple[str, ...] = TEST_COMMAND
    timeout_seconds: float = DEFAULT_TIMEOUT
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    report: dict | None = None
    counts: dict[str, int] = field(default_factory=dict)
    output_truncated: bool = False
    cleanup_ok: bool = True
    execution_reason: str | None = None
    source_hash: str | None = None
    tests_hash: str | None = None
    duration_seconds: float = 0


@dataclass
class _Capture:
    returncode: int
    stdout: bytes = b""
    stderr: bytes = b""
    timed_out: bool = False
    limited: bool = False


class _Failure(Exception):
    pass


def _capture(arguments, *, timeout, limit):
    """Bound combined pipe bytes while draining both streams without deadlock."""
    chunks = {"stdout": bytearray(), "stderr": bytearray()}
    total = 0
    timed_out = limited = False
    deadline = monotonic() + timeout
    with subprocess.Popen(arguments, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as process:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ, "stdout")
            selector.register(process.stderr, selectors.EVENT_READ, "stderr")
            try:
                while selector.get_map():
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        timed_out = True
                        break
                    for key, _ in selector.select(min(remaining, 0.1)):
                        data = os.read(key.fileobj.fileno(), min(65536, limit - total + 1))
                        if not data:
                            selector.unregister(key.fileobj)
                            continue
                        kept = data[:limit - total]
                        chunks[key.data].extend(kept)
                        total += len(kept)
                        if len(kept) < len(data):
                            limited = True
                            break
                    if limited:
                        break
                if not timed_out and not limited:
                    try:
                        process.wait(timeout=max(0.001, deadline - monotonic()))
                    except subprocess.TimeoutExpired:
                        timed_out = True
            finally:
                if process.poll() is None:
                    process.kill()  # This stops the CLI; container cleanup is separate.
                process.wait()
    return _Capture(process.returncode, bytes(chunks["stdout"]), bytes(chunks["stderr"]), timed_out, limited)


def _docker(*arguments, timeout=10, limit=OUTPUT_LIMIT):
    return _capture(["docker", *arguments], timeout=timeout, limit=limit)


def _checked(*arguments, reason, **kwargs):
    try:
        result = _docker(*arguments, **kwargs)
    except OSError:
        raise _Failure(reason) from None
    if result.timed_out or result.limited or result.returncode:
        raise _Failure(reason)
    return result.stdout


def _snapshot(root, destination=None):
    """Copy allowlisted source/data bytes, never hidden files or dependencies."""
    root = root.resolve()
    if not root.is_dir() or not (root / "tests").is_dir():
        raise _Failure("missing_tests_directory")
    manifest = {}
    total = 0
    for directory, folders, files in os.walk(root, followlinks=False):
        in_tests = is_test_path(Path(directory).relative_to(root).as_posix())
        folders[:] = sorted(name for name in folders if not name.startswith(".")
                            and (name != "__pycache__" if in_tests else name not in _EXCLUDED_DIRS))
        for name in folders:
            if (Path(directory) / name).is_symlink():
                raise _Failure("unsafe_workspace")
        for name in sorted(files):
            if name.startswith(".") or (Path(name).suffix == ".pyc" if in_tests else Path(name).suffix not in {".py", ".json", ".txt"}):
                continue
            if not in_tests and name.lower() in {"secrets.json", "secrets.txt", "credentials.json", "credentials.txt"}:
                continue
            source = Path(directory) / name
            if source.is_symlink() or not source.resolve().is_relative_to(root):
                raise _Failure("unsafe_workspace")
            relative = source.relative_to(root)
            with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    raise _Failure("unsafe_workspace")
                content = stream.read(SNAPSHOT_LIMIT - total + 1)
            total += len(content)
            if total > SNAPSHOT_LIMIT or len(manifest) >= SNAPSHOT_FILES:
                raise _Failure("snapshot_limit")
            manifest[relative.as_posix()] = hashlib.sha256(content).hexdigest()
            if destination is not None:
                target = destination / relative
                target.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
                target.write_bytes(content)
                target.chmod(0o644)
    digest = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    return digest


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("Duplicate JSON key")
        value[key] = item
    return value


def workspace_matches(workspace: Workspace, source_hash: str | None) -> bool:
    """Check current inputs against a runner fingerprint without executing code."""
    if not isinstance(source_hash, str) or not source_hash:
        return False
    try:
        return _snapshot(workspace.root) == source_hash
    except (_Failure, OSError, ValueError, RuntimeError):
        return False


def _reject_constant(value):
    raise ValueError("Non-standard JSON constant")


def _valid_issue(issue, *, suite=False):
    if not isinstance(issue, dict):
        return False
    keys = set(issue)
    if suite and "id" in keys:
        keys.remove("id")
    kind = issue.get("kind")
    if keys == {"kind", "exception_type", "message", "traceback"}:
        valid = kind in {"failure", "error", "expected_failure", "runner_error"}
    elif keys == {"kind", "reason"}:
        valid = kind == "skipped"
    elif keys == {"kind"}:
        valid = kind == "unexpected_success"
    elif suite and keys == {"kind", "message"}:
        valid = kind in {"load_error", "incomplete_run", "runner_error"}
    else:
        return False
    return valid and all(isinstance(value, str) for value in issue.values())


def _valid_row(row, *, subtest=False):
    keys = {"id", "outcome", "issues"} | ({"parent_id"} if subtest else set())
    if not isinstance(row, dict) or set(row) != keys:
        return False
    if not isinstance(row["id"], str) or not row["id"] or row["outcome"] not in _OUTCOMES:
        return False
    if not isinstance(row["issues"], list) or not all(_valid_issue(issue) for issue in row["issues"]):
        return False
    if any(issue["kind"] not in _ISSUE_OUTCOMES for issue in row["issues"]):
        return False
    expected = max((_ISSUE_OUTCOMES[issue["kind"]] for issue in row["issues"]), key=_OUTCOMES.get, default="passed")
    return row["outcome"] == expected or (row["outcome"] == "incomplete" and not row["issues"])


def validate_report(payload, exit_code):
    """Validate bounded schema-v1 bytes and return report, status and reason."""
    try:
        if len(payload) > REPORT_LIMIT:
            raise ValueError("Report too large")
        report = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        if not isinstance(report, dict) or set(report) != {"schema_version", "complete", "tests", "subtests", "suite_issues"}:
            raise ValueError("Invalid envelope")
        if type(report["schema_version"]) is not int or report["schema_version"] != 1 or type(report["complete"]) is not bool:
            raise ValueError("Invalid version or flag")
        if not all(isinstance(report[key], list) for key in ("tests", "subtests", "suite_issues")):
            raise ValueError("Invalid lists")
        if not all(_valid_row(row) for row in report["tests"]) or not all(_valid_row(row, subtest=True) for row in report["subtests"]):
            raise ValueError("Invalid test records")
        parents = {row["id"]: row for row in report["tests"]}
        if len(parents) != len(report["tests"]) or not all(_valid_issue(issue, suite=True) for issue in report["suite_issues"]):
            raise ValueError("Invalid IDs or suite issues")
        for row in report["subtests"]:
            parent = parents.get(row["parent_id"])
            if parent is None or _OUTCOMES[parent["outcome"]] < _OUTCOMES[row["outcome"]]:
                raise ValueError("Invalid parent relationship")
        if report["complete"] and (report["suite_issues"] or any(row["outcome"] == "incomplete" for row in report["tests"] + report["subtests"])):
            raise ValueError("Contradictory completion")
        if type(exit_code) is not int or exit_code != report_exit_code(report):
            return report, "unverified", "exit_status_mismatch"
        if not report["complete"]:
            reason = "load_error" if any(issue["kind"] == "load_error" for issue in report["suite_issues"]) else "incomplete_report"
            return report, "unverified", reason
        if not report["tests"]:
            return report, "unverified", "no_tests"
        if exit_code == 2:
            return report, "unverified", "skipped_or_expected_failure"
        return report, "passed" if exit_code == 0 else "failed", None
    except (ValueError, TypeError, KeyError, RecursionError):
        return None, "unverified", "invalid_report"


def _report_bytes(archive):
    """Read one regular report from docker cp's bounded tar stream; never extract."""
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
            members = tar.getmembers()
            if len(members) != 1 or members[0].name != "report.json" or not members[0].isfile():
                raise ValueError("Unexpected report member")
            if members[0].size > REPORT_LIMIT:
                raise ValueError("Oversized report")
            return tar.extractfile(members[0]).read(REPORT_LIMIT + 1)
    except (tarfile.TarError, ValueError, AttributeError, OSError):
        raise _Failure("invalid_report") from None


def _check_isolation(config, name, volume):
    host, settings = config["HostConfig"], config["Config"]
    mounts = {item["Destination"]: item for item in config["Mounts"]}
    if not (
        config["Name"] == "/" + name
        and host["NetworkMode"] == "none" and host["ReadonlyRootfs"] is True
        and settings["User"] == "65534:65534"
        and "ALL" in host["CapDrop"] and "no-new-privileges=true" in host["SecurityOpt"]
        and host["Memory"] == host["MemorySwap"] == 128 * 1024 * 1024
        and host["NanoCpus"] == 500000000 and host["PidsLimit"] == 16
        and len(config["Mounts"]) == 3 and set(mounts) == {"/demo", "/collector/test_runner.py", "/tmp"}
        and not mounts["/demo"]["RW"] and not mounts["/collector/test_runner.py"]["RW"]
        and mounts["/tmp"]["Type"] == "volume" and mounts["/tmp"]["Name"] == volume
        and settings["Entrypoint"] == ["/usr/bin/env"]
        and settings["Cmd"] == ["-i", "PATH=/usr/local/bin:/usr/bin:/bin", "HOME=/tmp", *TEST_COMMAND]
        and not any(value.startswith(("OPENROUTER_API_KEY=", "RESPAN_API_KEY=")) for value in settings["Env"])
    ):
        raise _Failure("isolation_error")


def _cleanup(name, volume):
    ok = True
    for remove, inventory, target in (
        (("rm", "--force", name), ("ps", "--all", "--filter", "name=" + name, "--format", "{{.Names}}"), name),
        (("volume", "rm", volume), ("volume", "ls", "--filter", "name=" + volume, "--format", "{{.Name}}"), volume),
    ):
        try:
            removed = _docker(*remove)
            if removed.timed_out or removed.limited or removed.returncode:
                listed = _docker(*inventory)
                if listed.timed_out or listed.limited or listed.returncode or target in listed.stdout.decode("utf-8", errors="replace").splitlines():
                    ok = False
        except OSError:
            ok = False
    return ok


def run_demo_tests(workspace: Workspace, *, timeout_seconds=DEFAULT_TIMEOUT, output_limit=OUTPUT_LIMIT,
                   test_baseline: TestBaseline | None = None, announce=True):
    """Verify a fixed full suite, returning bounded output and controlled reasons."""
    if type(timeout_seconds) not in (int, float) or not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be a positive finite number")
    if type(output_limit) is not int or output_limit <= 0:
        raise ValueError("output_limit must be a positive integer")
    result = DockerTestResult(timeout_seconds=timeout_seconds)
    started = monotonic()
    if announce:
        print("Test command: " + " ".join(TEST_COMMAND))
        print(f"Test suite timeout: {timeout_seconds} seconds")
    name = "icode-tests-" + uuid4().hex
    volume = name + "-report"
    attempted_create = False
    try:
        baseline = test_baseline if test_baseline is not None else TestBaseline.capture(workspace)
        baseline.verify(workspace.root)
        result.tests_hash = baseline.digest
        _checked("version", "--format", "{{.Server.Version}}", reason="docker_unavailable")
        _checked("image", "inspect", PYTHON_IMAGE, "--format", "{{.Id}}", reason="image_unavailable")
        with tempfile.TemporaryDirectory(prefix="icode-tests-") as temporary:
            directory = Path(temporary)
            snapshot = directory / "demo"
            snapshot.mkdir(mode=0o755)
            result.source_hash = _snapshot(workspace.root, snapshot)
            baseline.verify(snapshot)
            baseline.verify(workspace.root)
            collector = directory / "test_runner.py"
            collector.write_bytes(Path(__file__).with_name("test_runner.py").read_bytes())
            collector.chmod(0o644)
            attempted_create = True
            try:
                _checked(
                    "create", "--pull=never", "--name", name, "--network", "none", "--user", "65534:65534",
                    "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges=true",
                    "--memory", "128m", "--memory-swap", "128m", "--cpus", "0.5", "--pids-limit", "16",
                    "--ulimit", "core=0", "--ulimit", "nofile=64:64", "--log-driver", "none",
                    "--mount", f"type=bind,source={snapshot},target=/demo,readonly",
                    "--mount", f"type=bind,source={collector},target=/collector/test_runner.py,readonly",
                    "--mount", f"type=volume,source={volume},target=/tmp", "--workdir", "/demo",
                    "--entrypoint", "/usr/bin/env", PYTHON_IMAGE,
                    "-i", "PATH=/usr/local/bin:/usr/bin:/bin", "HOME=/tmp", *TEST_COMMAND,
                    reason="container_create_failed",
                )
                config = json.loads(_checked("inspect", name, reason="isolation_error"))[0]
                _check_isolation(config, name, volume)
                execution = _docker("start", "--attach", name, timeout=timeout_seconds, limit=output_limit)
                result.stdout = execution.stdout.decode("utf-8", errors="replace")
                result.stderr = execution.stderr.decode("utf-8", errors="replace")
                result.output_truncated = execution.limited
                if execution.timed_out or execution.limited:
                    raise _Failure("timeout" if execution.timed_out else "output_limit")
                state = json.loads(_checked("inspect", "--format", "{{json .State}}", name, reason="execution_error"))
                if state["Status"] != "exited" or state["Running"] or state["OOMKilled"] or type(state["ExitCode"]) is not int:
                    raise _Failure("execution_error")
                result.exit_code = state["ExitCode"]
                if execution.returncode != result.exit_code:
                    raise _Failure("execution_error")
                archive = _checked("cp", name + ":/tmp/report.json", "-", reason="missing_report", limit=REPORT_LIMIT + 65536)
                result.report, result.status, result.reason = validate_report(_report_bytes(archive), result.exit_code)
                if result.report is not None:
                    result.counts = dict(Counter(row["outcome"] for row in result.report["tests"]))
                baseline.verify(snapshot)
                baseline.verify(workspace.root)
                if _snapshot(workspace.root) != result.source_hash:
                    raise _Failure("workspace_changed")
            finally:
                result.cleanup_ok = _cleanup(name, volume)
    except (_Failure, TestIntegrityError) as failure:
        result.status, result.reason = "unverified", str(failure)
    except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError):
        result.status, result.reason = "unverified", "runner_error"
    finally:
        if attempted_create and not result.cleanup_ok:
            result.execution_reason = result.reason
            result.status, result.reason = "unverified", "cleanup_failed"
        result.duration_seconds = monotonic() - started
    return result
