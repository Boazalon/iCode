"""Authored runner stubs for orchestration tests; no Docker or code execution."""

from harness.docker_test_runner import DockerTestResult, _snapshot


def passed_test_run(workspace, *, test_baseline, announce=False):
    test_baseline.verify(workspace.root)
    return DockerTestResult(
        status="passed", exit_code=0, counts={"passed": 1},
        source_hash=_snapshot(workspace.root), tests_hash=test_baseline.digest,
        report={"schema_version": 1, "complete": True, "subtests": [], "suite_issues": [],
                "tests": [{"id": "mock_suite.Example.test_value", "outcome": "passed", "issues": []}]},
    )
