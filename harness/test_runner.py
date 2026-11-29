"""Structured unittest collection; run untrusted suites only in isolation.

This module has no Docker, model, tracing or tool-loop integration. JSON goes to
an explicit new file; normal unittest output stays on the runner's stream.
"""

import argparse
import json
from pathlib import Path
import sys
import traceback
import unittest


_PRIORITY = {
    "incomplete": 0, "passed": 1, "expected_failure": 2, "skipped": 3,
    "unexpected_success": 4, "failed": 5, "error": 6,
}


def _exception_issue(kind, err):
    return {
        "kind": kind,
        "exception_type": err[0].__name__,
        "message": str(err[1]),
        "traceback": "".join(traceback.format_exception(*err)),
    }


class StructuredTestResult(unittest.TextTestResult):
    """Add records to normal unittest reporting without changing base outcomes."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.report = {
            "schema_version": 1, "complete": False,
            "tests": [], "subtests": [], "suite_issues": [],
        }
        self._current = None
        self.stopped_tests = 0

    @staticmethod
    def _update(row, outcome, issue=None):
        if _PRIORITY[outcome] > _PRIORITY[row["outcome"]]:
            row["outcome"] = outcome
        if issue is not None:
            row["issues"].append(issue)

    def _record(self, test, outcome, issue=None):
        if self._current is not None and self._current[0] is test:
            self._update(self._current[1], outcome, issue)
        else:
            self.report["suite_issues"].append({
                "id": test.id(), **(issue or {"kind": outcome}),
            })

    def startTest(self, test):
        super().startTest(test)
        row = {"id": test.id(), "outcome": "incomplete", "issues": []}
        self.report["tests"].append(row)
        self._current = (test, row)

    def stopTest(self, test):
        super().stopTest(test)
        self.stopped_tests += 1
        self._current = None

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, "passed")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, "failed", _exception_issue("failure", err))

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, "error", _exception_issue("error", err))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        issue = {"kind": "skipped", "reason": reason}
        if self._current is not None and self._current[0] is not test:
            parent, row = self._current
            self.report["subtests"].append({
                "parent_id": parent.id(), "id": test.id(),
                "outcome": "skipped", "issues": [issue],
            })
            self._update(row, "skipped", issue)
        else:
            self._record(test, "skipped", issue)

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._record(test, "expected_failure", _exception_issue("expected_failure", err))

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._record(test, "unexpected_success", {"kind": "unexpected_success"})

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        outcome, issue = "passed", None
        if err is not None:
            failed = issubclass(err[0], test.failureException)
            outcome = "failed" if failed else "error"
            issue = _exception_issue("failure" if failed else "error", err)
            self._record(test, outcome, issue)
        self.report["subtests"].append({
            "parent_id": test.id(), "id": subtest.id(), "outcome": outcome,
            "issues": [] if issue is None else [issue],
        })


def run_suite(suite, report_path, *, stream=None, verbosity=1, loader_errors=()):
    """Execute a suite and write schema v1, including incomplete exception exits.

    Existing reports are rejected before test execution. Interruptions/errors
    propagate after reporting; external process termination may leave an empty
    report, which a future host-side validator must reject.
    """
    result = None

    def make_result(*args, **kwargs):
        nonlocal result
        result = StructuredTestResult(*args, **kwargs)
        result.report["suite_issues"].extend(
            {"kind": "load_error", "message": error} for error in loader_errors
        )
        return result

    expected = suite.countTestCases()
    runner = unittest.TextTestRunner(
        stream=stream, verbosity=verbosity, resultclass=make_result,
    )
    with Path(report_path).open("x", encoding="utf-8") as report_file:
        completed = False
        try:
            runner.run(suite)
            completed = True
        except BaseException:
            if result is not None:
                result.report["suite_issues"].append(_exception_issue("runner_error", sys.exc_info()))
            raise
        finally:
            report = result.report if result is not None else {
                "schema_version": 1, "complete": False, "tests": [], "subtests": [],
                "suite_issues": [{"kind": "runner_error", "message": "No result was created."}],
            }
            if result is not None:
                finished = (
                    result.testsRun == expected == result.stopped_tests
                    and not result.shouldStop
                    and all(row["outcome"] != "incomplete" for row in report["tests"])
                )
                if completed and not finished:
                    report["suite_issues"].append({
                        "kind": "incomplete_run", "message": "Not all loaded tests finished normally.",
                    })
                report["complete"] = completed and finished and not report["suite_issues"]
            json.dump(report, report_file, ensure_ascii=True, allow_nan=False, indent=2)
            report_file.write("\n")
    return result


def report_exit_code(report):
    """Conservative standalone policy, not a replacement for host validation."""
    if not report["complete"] or report["suite_issues"]:
        return 2
    rows = report["tests"] + report["subtests"]
    if any(row["outcome"] in ("failed", "error", "unexpected_success") for row in rows):
        return 1
    if not report["tests"] or any(row["outcome"] != "passed" for row in rows):
        return 2
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-directory", required=True)
    parser.add_argument("--top-level-directory", required=True)
    parser.add_argument("--report", required=True)
    args = parser.parse_args(argv)
    loader = unittest.TestLoader()
    try:
        suite = loader.discover(args.start_directory, top_level_dir=args.top_level_directory)
    except Exception:
        loader.errors.append(traceback.format_exc())
        sys.stderr.write(loader.errors[-1])
        suite = unittest.TestSuite()
    result = run_suite(suite, args.report, verbosity=2, loader_errors=loader.errors)
    return report_exit_code(result.report)


if __name__ == "__main__":
    raise SystemExit(main())
