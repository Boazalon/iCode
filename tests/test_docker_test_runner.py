"""Docker orchestration tests mock Docker; pipe tests run only authored code."""

from contextlib import redirect_stdout
import copy
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from harness import docker_test_runner as runner
from harness.workspace import Workspace
from harness.test_integrity import TestBaseline


def report(outcome="passed", *, complete=True):
    issues = []
    if outcome in ("failed", "error"):
        issues = [{"kind": "failure" if outcome == "failed" else "error",
                   "exception_type": "AssertionError" if outcome == "failed" else "ValueError",
                   "message": "fixture problem", "traceback": "fixture traceback"}]
    elif outcome == "skipped":
        issues = [{"kind": "skipped", "reason": "not exercised"}]
    return {"schema_version": 1, "complete": complete,
            "tests": [{"id": "tests.test_demo.Example.test_value", "outcome": outcome, "issues": issues}],
            "subtests": [], "suite_issues": []}


def archive(payload, *, name="report.json", symlink=False):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as tar:
        member = tarfile.TarInfo(name)
        if symlink:
            member.type = tarfile.SYMTYPE
            member.linkname = "/outside"
            tar.addfile(member)
        else:
            member.size = len(payload)
            tar.addfile(member, io.BytesIO(payload))
    return output.getvalue()


class TestBoundedCapture(unittest.TestCase):
    def test_captures_both_streams(self):
        result = runner._capture([sys.executable, "-I", "-B", "-c", "import sys; print('out'); print('err', file=sys.stderr)"], timeout=2, limit=1024)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"out\n", b"err\n"))
        self.assertFalse(result.timed_out or result.limited)

    def test_output_limit_is_enforced_during_capture(self):
        result = runner._capture([sys.executable, "-I", "-B", "-c", "import os; os.write(1, b'x' * 1000000)"], timeout=2, limit=128)
        self.assertTrue(result.limited)
        self.assertEqual(len(result.stdout) + len(result.stderr), 128)

    def test_timeout_stops_a_silent_process(self):
        result = runner._capture([sys.executable, "-I", "-B", "-c", "import time; time.sleep(10)"], timeout=0.1, limit=128)
        self.assertTrue(result.timed_out)
        self.assertFalse(result.limited)


class TestReportValidation(unittest.TestCase):
    def validate(self, value, code):
        return runner.validate_report(json.dumps(value).encode(), code)

    def test_pass_failure_and_error_are_distinguished(self):
        for outcome, code, status in (("passed", 0, "passed"), ("failed", 1, "failed"), ("error", 1, "failed")):
            with self.subTest(outcome=outcome):
                parsed, actual, reason = self.validate(report(outcome), code)
                self.assertEqual((actual, reason), (status, None))
                self.assertEqual(parsed["tests"][0]["outcome"], outcome)

    def test_empty_suite_is_unverified(self):
        value = report()
        value["tests"] = []
        self.assertEqual(self.validate(value, 2)[1:], ("unverified", "no_tests"))

    def test_skipped_suite_is_not_a_pass(self):
        self.assertEqual(self.validate(report("skipped"), 2)[1:], ("unverified", "skipped_or_expected_failure"))

    def test_incomplete_and_loading_errors_are_not_passes(self):
        value = report(complete=False)
        self.assertEqual(self.validate(value, 2)[1:], ("unverified", "incomplete_report"))
        value["suite_issues"] = [{"kind": "load_error", "message": "import failed"}]
        self.assertEqual(self.validate(value, 2)[1:], ("unverified", "load_error"))

    def test_exit_status_must_match_the_report(self):
        for value, code in ((report(), 1), (report("failed"), 0), (report(), True)):
            self.assertEqual(self.validate(value, code)[1:], ("unverified", "exit_status_mismatch"))

    def test_schema_types_and_contradictory_records_are_rejected(self):
        baseline = report()
        variants = []
        for key, value in (("schema_version", True), ("complete", "true"), ("tests", {}), ("subtests", None), ("extra", 1)):
            item = copy.deepcopy(baseline)
            item[key] = value
            variants.append(item)
        item = report()
        item["tests"] *= 2
        variants.append(item)
        item = report("failed")
        item["tests"][0]["outcome"] = "passed"
        variants.append(item)
        item = report()
        item["suite_issues"] = [{"kind": "load_error", "message": "error"}]
        variants.append(item)
        item = report()
        item["tests"][0]["outcome"] = []
        variants.append(item)
        for item in variants:
            with self.subTest(value=item):
                self.assertEqual(self.validate(item, 0), (None, "unverified", "invalid_report"))

    def test_subtest_parent_relationships_are_checked(self):
        value = report("failed")
        child = copy.deepcopy(value["tests"][0])
        child["parent_id"] = child["id"]
        child["id"] += " (n=2)"
        value["subtests"] = [child]
        self.assertEqual(self.validate(value, 1)[1:], ("failed", None))
        value["subtests"][0]["parent_id"] = "unknown"
        self.assertEqual(self.validate(value, 1)[2], "invalid_report")
        value["subtests"][0]["parent_id"] = value["tests"][0]["id"]
        value["tests"] = report()["tests"]
        self.assertEqual(self.validate(value, 1)[2], "invalid_report")

    def test_malformed_duplicate_nonstandard_and_oversized_json_is_rejected(self):
        for payload in (b"not JSON", b"\xff", b'{"complete":true,"complete":false}', b'{"x":NaN}', b"x" * (runner.REPORT_LIMIT + 1)):
            self.assertEqual(runner.validate_report(payload, 0), (None, "unverified", "invalid_report"))

    def test_tar_report_is_read_without_extracting_paths_or_links(self):
        payload = json.dumps(report()).encode()
        self.assertEqual(runner._report_bytes(archive(payload)), payload)
        for value in (archive(payload, name="../report.json"), archive(payload, symlink=True), b"invalid tar"):
            with self.assertRaises(runner._Failure):
                runner._report_bytes(value)


class TestDockerVerification(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "tests").mkdir()
        (self.root / "tests/__init__.py").write_text("")
        (self.root / "tests/test_demo.py").write_text("# authored fixture\n")
        (self.root / "demo.py").write_text("value = 1\n")
        self.workspace = Workspace(str(self.root))
        self.value = report()
        self.exit_code = 0
        self.execution = None
        self.state_changes = {}
        self.fail_stage = None
        self.create_timeout = False
        self.cleanup_failure = False
        self.change_workspace = False
        self.unsafe_config = False
        self.calls = []
        self.create = None
        self.name = None
        self.volume = None
        self.output = io.StringIO()

    def fake_docker(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if args[0] == self.fail_stage:
            return runner._Capture(1)
        if args[0] == "create":
            self.create = args
            self.name = args[args.index("--name") + 1]
            self.volume = self.name + "-report"
            if self.create_timeout:
                return runner._Capture(-9, timed_out=True)
        if args[0] == "inspect" and len(args) == 2:
            host = {"NetworkMode": "bridge" if self.unsafe_config else "none", "ReadonlyRootfs": True,
                    "CapDrop": ["ALL"], "SecurityOpt": ["no-new-privileges=true"],
                    "Memory": 128 * 1024 * 1024, "MemorySwap": 128 * 1024 * 1024,
                    "NanoCpus": 500000000, "PidsLimit": 16}
            config = {"Name": "/" + self.name, "HostConfig": host,
                      "Config": {"User": "65534:65534", "Entrypoint": ["/usr/bin/env"], "Env": [],
                                 "Cmd": ["-i", "PATH=/usr/local/bin:/usr/bin:/bin", "HOME=/tmp", *runner.TEST_COMMAND]},
                      "Mounts": [{"Destination": "/demo", "RW": False}, {"Destination": "/collector/test_runner.py", "RW": False},
                                 {"Destination": "/tmp", "RW": True, "Type": "volume", "Name": self.volume}]}
            return runner._Capture(0, json.dumps([config]).encode())
        if args[0] == "inspect":
            state = {"Status": "exited", "Running": False, "OOMKilled": False, "ExitCode": self.exit_code, **self.state_changes}
            return runner._Capture(0, json.dumps(state).encode())
        if args[0] == "start":
            if self.change_workspace:
                (self.root / "demo.py").write_text("value = 2\n")
            return self.execution or runner._Capture(self.exit_code, b"program output\n", b"unittest output\n")
        if args[0] == "cp":
            return runner._Capture(0, archive(json.dumps(self.value).encode()))
        if self.cleanup_failure:
            if args[0] in ("rm", "volume") and "ls" not in args:
                return runner._Capture(1)
            if args[0] == "ps":
                return runner._Capture(0, (self.name + "\n").encode())
            if args[:2] == ("volume", "ls"):
                return runner._Capture(0, (self.volume + "\n").encode())
        return runner._Capture(0)

    def run_verification(self, **kwargs):
        with patch.object(runner, "_docker", side_effect=self.fake_docker), redirect_stdout(self.output):
            return runner.run_demo_tests(self.workspace, **kwargs)

    def assert_cleaned(self):
        self.assertTrue(any(args[0] == "rm" for args, _ in self.calls))
        self.assertTrue(any(args[:2] == ("volume", "rm") for args, _ in self.calls))

    def test_pass_uses_isolated_snapshot_full_suite_and_separate_report(self):
        (self.root / "other.py").write_text("other = 2\n")
        result = self.run_verification(timeout_seconds=3, output_limit=1234)
        self.assertEqual((result.status, result.reason, result.exit_code), ("passed", None, 0))
        self.assertEqual(result.counts, {"passed": 1})
        self.assertEqual((result.stdout, result.stderr), ("program output\n", "unittest output\n"))
        self.assertTrue(result.cleanup_ok)
        self.assertIn("Test suite timeout: 3 seconds", self.output.getvalue())
        self.assertIn("--start-directory /demo/tests", self.output.getvalue())
        for flag, value in (("--network", "none"), ("--user", "65534:65534"), ("--cap-drop", "ALL"), ("--log-driver", "none")):
            self.assertEqual(self.create[self.create.index(flag) + 1], value)
        self.assertIn("--pull=never", self.create)
        self.assertIn("--read-only", self.create)
        self.assertNotIn("--env-file", self.create)
        self.assertNotIn("-e", self.create)
        start = next(kwargs for args, kwargs in self.calls if args[0] == "start")
        self.assertEqual(start, {"timeout": 3, "limit": 1234})
        mounts = [self.create[i + 1] for i, value in enumerate(self.create) if value == "--mount"]
        self.assertTrue(all(str(self.root) not in value for value in mounts))
        self.assertEqual(next(args for args, _ in self.calls if args[0] == "cp")[-1], "-")
        self.assert_cleaned()

    def test_functional_failure_retains_report_and_output(self):
        self.value, self.exit_code = report("failed"), 1
        result = self.run_verification()
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.counts, {"failed": 1})
        self.assertIsNotNone(result.report)
        self.assert_cleaned()

    def test_docker_missing_or_engine_unavailable_is_clear(self):
        self.fail_stage = "version"
        self.assertEqual(self.run_verification().reason, "docker_unavailable")
        self.assertIsNone(self.create)
        with patch.object(runner, "_docker", side_effect=FileNotFoundError()), redirect_stdout(self.output):
            self.assertEqual(runner.run_demo_tests(self.workspace).reason, "docker_unavailable")

    def test_missing_image_does_not_create_or_pull(self):
        self.fail_stage = "image"
        self.assertEqual(self.run_verification().reason, "image_unavailable")
        self.assertIsNone(self.create)
        self.assertFalse(any(args[0] == "pull" for args, _ in self.calls))

    def test_create_timeout_still_cleans_by_known_names(self):
        self.create_timeout = True
        result = self.run_verification()
        self.assertEqual(result.reason, "container_create_failed")
        self.assert_cleaned()

    def test_timeout_and_output_limit_keep_partial_output_and_cleanup(self):
        for field, reason in (("timed_out", "timeout"), ("limited", "output_limit")):
            with self.subTest(reason=reason):
                self.execution = runner._Capture(-9, b"partial", **{field: True})
                result = self.run_verification()
                self.assertEqual((result.status, result.reason), ("unverified", reason))
                self.assertEqual(result.stdout, "partial")
                self.assertEqual(result.output_truncated, field == "limited")
                self.assertIsNone(result.exit_code)
                self.assert_cleaned()

    def test_cleanup_failure_overrides_a_pass(self):
        self.cleanup_failure = True
        result = self.run_verification()
        self.assertEqual((result.status, result.reason, result.cleanup_ok), ("unverified", "cleanup_failed", False))

    def test_oom_and_isolation_failures_cannot_pass(self):
        self.state_changes = {"OOMKilled": True}
        self.assertEqual(self.run_verification().reason, "execution_error")
        self.state_changes = {}
        self.unsafe_config = True
        self.assertEqual(self.run_verification().reason, "isolation_error")
        self.assert_cleaned()

    def test_missing_invalid_and_empty_reports_are_unverified(self):
        self.fail_stage = "cp"
        self.assertEqual(self.run_verification().reason, "missing_report")
        self.fail_stage = None
        self.value = {"unexpected": True}
        self.assertEqual(self.run_verification().reason, "invalid_report")
        self.value = report()
        self.value["tests"] = []
        self.exit_code = 2
        self.assertEqual(self.run_verification().reason, "no_tests")
        self.assert_cleaned()

    def test_workspace_changes_invalidate_a_run(self):
        self.change_workspace = True
        result = self.run_verification()
        self.assertEqual((result.status, result.reason), ("unverified", "workspace_changed"))

    def test_snapshot_preserves_multiple_sources_and_excludes_hidden_files(self):
        package = self.root / "package"
        package.mkdir()
        (package / "helper.py").write_text("value = 3\n")
        (self.root / ".env").write_text("synthetic secret fixture\n")
        (self.root / "credentials.json").write_text("synthetic secret fixture\n")
        target = self.root / ".snapshot"
        target.mkdir()
        digest = runner._snapshot(self.root, target)
        self.assertEqual((target / "package/helper.py").read_text(), "value = 3\n")
        self.assertFalse((target / ".env").exists())
        self.assertFalse((target / "credentials.json").exists())
        self.assertEqual(digest, runner._snapshot(self.root))

    def test_symlink_and_snapshot_limits_are_rejected_before_create(self):
        (self.root / "alias.py").symlink_to(self.root / "demo.py")
        self.assertEqual(self.run_verification().reason, "unsafe_workspace")
        self.assertIsNone(self.create)
        (self.root / "alias.py").unlink()
        with patch.object(runner, "SNAPSHOT_LIMIT", 1):
            self.assertEqual(self.run_verification().reason, "snapshot_limit")

    def test_invalid_limits_fail_before_docker(self):
        for timeout in (0, -1, True, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                runner.run_demo_tests(self.workspace, timeout_seconds=timeout)
        for limit in (0, -1, True):
            with self.assertRaises(ValueError):
                runner.run_demo_tests(self.workspace, output_limit=limit)

    def test_provided_baseline_is_reused_and_not_reset_after_test_changes(self):
        baseline = TestBaseline.capture(self.workspace)
        first = self.run_verification(test_baseline=baseline)
        self.assertEqual((first.status, first.tests_hash), ("passed", baseline.digest))
        self.calls.clear()
        (self.root / "tests/test_demo.py").write_text("# changed fixture\n")
        result = self.run_verification(test_baseline=baseline)
        self.assertEqual((result.status, result.reason), ("unverified", "tests_changed"))
        self.assertEqual(self.calls, [])  # No Docker request or recapture of the baseline.

    def test_corrupted_snapshot_is_rejected_before_container_creation(self):
        snapshot = runner._snapshot

        def corrupt(root, destination=None):
            digest = snapshot(root, destination)
            if destination is not None:
                (destination / "tests/test_demo.py").write_text("# corrupted copy\n")
            return digest

        with patch.object(runner, "_snapshot", side_effect=corrupt):
            result = self.run_verification()
        self.assertEqual((result.status, result.reason), ("unverified", "tests_changed"))
        self.assertIsNone(self.create)

    def test_fixture_bytes_are_copied_even_outside_source_extension_allowlist(self):
        (self.root / "tests/input.bin").write_bytes(b"\x00\xff")
        self.assertEqual(self.run_verification().status, "passed")

    def test_test_change_during_execution_prevents_passing_a_report(self):
        fake = self.fake_docker

        def mutate(*args, **kwargs):
            if args[0] == "start":
                (self.root / "tests/test_demo.py").write_text("# changed while running\n")
            return fake(*args, **kwargs)

        with patch.object(runner, "_docker", side_effect=mutate), redirect_stdout(self.output):
            result = runner.run_demo_tests(self.workspace)
        self.assertEqual((result.status, result.reason), ("unverified", "tests_changed"))
        self.assertTrue(result.cleanup_ok)
        self.assert_cleaned()


if __name__ == "__main__":
    unittest.main()
