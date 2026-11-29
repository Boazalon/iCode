"""Collector tests use authored fixtures, never execute the generated demo."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from harness.test_runner import main, report_exit_code, run_suite


def example_suite(body, **attributes):
    case = type("Example", (unittest.TestCase,), {"test_example": body, **attributes})
    return unittest.TestLoader().loadTestsFromTestCase(case)


class TestStructuredCollection(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.report_path = self.directory / "report.json"
        self.stream = io.StringIO()

    def collect(self, suite, **kwargs):
        result = run_suite(suite, self.report_path, stream=self.stream, verbosity=2, **kwargs)
        report = json.loads(self.report_path.read_text())
        self.assertEqual(report, result.report)
        self.assertEqual(set(report), {"schema_version", "complete", "tests", "subtests", "suite_issues"})
        self.assertEqual(report["schema_version"], 1)
        return result, report

    def test_success_retains_native_output_and_records_explicit_success(self):
        result, report = self.collect(example_suite(lambda case: case.assertEqual(2 + 2, 4)))
        self.assertEqual(result.testsRun, 1)
        self.assertTrue(result.wasSuccessful())
        self.assertTrue(report["complete"])
        self.assertEqual(report["tests"], [{
            "id": __name__ + ".Example.test_example", "outcome": "passed", "issues": [],
        }])
        self.assertEqual(report["subtests"], [])
        self.assertEqual(report["suite_issues"], [])
        self.assertIn("test_example", self.stream.getvalue())
        self.assertIn(" ... ok", self.stream.getvalue())
        self.assertIn("Ran 1 test", self.stream.getvalue())
        self.assertIn("\nOK\n", self.stream.getvalue())
        self.assertNotIn('"schema_version"', self.stream.getvalue())
        self.assertEqual(report_exit_code(report), 0)

    def test_failure_keeps_base_failure_and_exception_details(self):
        result, report = self.collect(example_suite(lambda case: case.fail("wrong answer")))
        self.assertTrue(report["complete"])
        self.assertFalse(result.wasSuccessful())
        self.assertEqual(len(result.failures), 1)
        self.assertEqual(report["tests"][0]["outcome"], "failed")
        issue = report["tests"][0]["issues"][0]
        self.assertEqual(issue["kind"], "failure")
        self.assertEqual(issue["exception_type"], "AssertionError")
        self.assertEqual(issue["message"], "wrong answer")
        self.assertIn("AssertionError: wrong answer", issue["traceback"])
        self.assertIn("FAILED (failures=1)", self.stream.getvalue())
        self.assertEqual(report_exit_code(report), 1)

    def test_error_is_distinct_from_assertion_failure(self):
        def body(case):
            raise ValueError("bad value")

        result, report = self.collect(example_suite(body))
        self.assertEqual(len(result.errors), 1)
        self.assertEqual(result.failures, [])
        self.assertTrue(report["complete"])
        self.assertEqual(report["tests"][0]["outcome"], "error")
        self.assertEqual(report["tests"][0]["issues"][0]["exception_type"], "ValueError")
        self.assertIn("ValueError: bad value", self.stream.getvalue())
        self.assertEqual(report_exit_code(report), 1)

    def test_empty_suite_can_complete_but_is_not_verified(self):
        result, report = self.collect(unittest.TestSuite())
        self.assertEqual(result.testsRun, 0)
        self.assertTrue(report["complete"])
        self.assertEqual(report["tests"], [])
        self.assertEqual(report_exit_code(report), 2)

    def test_skipped_test_is_not_a_success(self):
        body = unittest.skip("not available")(lambda case: case.fail("must not run"))
        result, report = self.collect(example_suite(body))
        self.assertTrue(result.wasSuccessful())  # Native unittest behavior is unchanged.
        self.assertEqual(len(result.skipped), 1)
        self.assertTrue(report["complete"])
        self.assertEqual(report["tests"][0]["outcome"], "skipped")
        self.assertEqual(report["tests"][0]["issues"], [{"kind": "skipped", "reason": "not available"}])
        self.assertEqual(report_exit_code(report), 2)

    def test_expected_failure_is_reported_without_becoming_a_success(self):
        body = unittest.expectedFailure(lambda case: case.fail("known defect"))
        result, report = self.collect(example_suite(body))
        self.assertEqual(len(result.expectedFailures), 1)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(report["tests"][0]["outcome"], "expected_failure")
        self.assertEqual(report["tests"][0]["issues"][0]["message"], "known defect")
        self.assertEqual(report_exit_code(report), 2)

    def test_unexpected_success_is_a_failure_outcome(self):
        result, report = self.collect(example_suite(unittest.expectedFailure(lambda case: None)))
        self.assertEqual(len(result.unexpectedSuccesses), 1)
        self.assertFalse(result.wasSuccessful())
        self.assertEqual(report["tests"][0]["outcome"], "unexpected_success")
        self.assertEqual(report_exit_code(report), 1)

    def test_successful_subtests_do_not_inflate_parent_successes(self):
        def body(case):
            for value in (1, 2, 3):
                with case.subTest(value=value):
                    case.assertGreater(value, 0)

        result, report = self.collect(example_suite(body))
        self.assertEqual(result.testsRun, 1)
        self.assertEqual([row["outcome"] for row in report["tests"]], ["passed"])
        self.assertEqual([row["outcome"] for row in report["subtests"]], ["passed"] * 3)
        self.assertTrue(all(row["parent_id"] == report["tests"][0]["id"] for row in report["subtests"]))
        self.assertEqual(report_exit_code(report), 0)

    def test_two_failed_subtests_are_one_failed_parent(self):
        def body(case):
            for value in (1, 2):
                with case.subTest(value=value):
                    case.fail("subtest failure")

        result, report = self.collect(example_suite(body))
        self.assertEqual(result.testsRun, 1)
        self.assertEqual(len(result.failures), 2)
        self.assertEqual([row["outcome"] for row in report["tests"]], ["failed"])
        self.assertEqual(len(report["tests"][0]["issues"]), 2)
        self.assertEqual([row["outcome"] for row in report["subtests"]], ["failed", "failed"])
        self.assertNotEqual(report["subtests"][0]["id"], report["subtests"][1]["id"])
        self.assertEqual(report_exit_code(report), 1)

    def test_mixed_subtests_preserve_all_details_and_parent_error_precedence(self):
        def body(case):
            with case.subTest(value="pass"):
                case.assertTrue(True)
            with case.subTest(value="failure"):
                case.fail("sub failure")
            with case.subTest(value="error"):
                raise RuntimeError("sub error")
            with case.subTest(value="skip"):
                case.skipTest("sub unavailable")

        result, report = self.collect(example_suite(body))
        self.assertEqual((len(result.failures), len(result.errors), len(result.skipped)), (1, 1, 1))
        self.assertEqual([row["outcome"] for row in report["tests"]], ["error"])
        self.assertEqual([row["outcome"] for row in report["subtests"]], ["passed", "failed", "error", "skipped"])
        self.assertTrue(report["complete"])
        self.assertEqual(report_exit_code(report), 1)

    def test_parent_success_callback_does_not_erase_skipped_subtest(self):
        def body(case):
            with case.subTest(value=0):
                case.skipTest("not exercised")
            with case.subTest(value=1):
                case.assertEqual(1, 1)

        result, report = self.collect(example_suite(body))
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(report["tests"][0]["outcome"], "skipped")
        self.assertEqual([row["outcome"] for row in report["subtests"]], ["skipped", "passed"])
        self.assertEqual(report_exit_code(report), 2)

    def test_failure_then_teardown_error_is_one_parent_with_two_issues(self):
        def teardown(case):
            raise RuntimeError("cleanup error")

        result, report = self.collect(example_suite(lambda case: case.fail("body failure"), tearDown=teardown))
        self.assertEqual((len(result.failures), len(result.errors)), (1, 1))
        self.assertEqual(len(report["tests"]), 1)
        self.assertEqual(report["tests"][0]["outcome"], "error")
        self.assertEqual([issue["kind"] for issue in report["tests"][0]["issues"]], ["failure", "error"])

    def test_class_setup_error_is_a_suite_issue_without_a_started_test(self):
        def setup(cls):
            raise RuntimeError("class setup failed")

        result, report = self.collect(example_suite(lambda case: case.fail("must not run"), setUpClass=classmethod(setup)))
        self.assertEqual(result.testsRun, 0)
        self.assertEqual(len(result.errors), 1)
        self.assertEqual(report["tests"], [])
        self.assertEqual(report["suite_issues"][0]["message"], "class setup failed")
        self.assertIn("setUpClass", report["suite_issues"][0]["id"])
        self.assertFalse(report["complete"])
        self.assertEqual(report_exit_code(report), 2)

    def test_class_teardown_error_prevents_verification_of_passed_tests(self):
        def teardown(cls):
            raise RuntimeError("class cleanup failed")

        result, report = self.collect(example_suite(lambda case: None, tearDownClass=classmethod(teardown)))
        self.assertEqual(result.testsRun, 1)
        self.assertEqual(report["tests"][0]["outcome"], "passed")
        self.assertIn("tearDownClass", report["suite_issues"][0]["id"])
        self.assertFalse(report["complete"])
        self.assertEqual(report_exit_code(report), 2)

    def test_class_setup_skip_is_not_reported_as_a_success(self):
        def setup(cls):
            raise unittest.SkipTest("class unavailable")

        result, report = self.collect(example_suite(lambda case: None, setUpClass=classmethod(setup)))
        self.assertEqual(result.testsRun, 0)
        self.assertEqual(report["suite_issues"][0]["reason"], "class unavailable")
        self.assertEqual(report_exit_code(report), 2)

    def test_loader_failure_is_explicit_even_when_unittest_runs_a_placeholder(self):
        module_name = "test_icode_collector_broken_import"
        (self.directory / (module_name + ".py")).write_text("raise ImportError('loading sentinel')\n")
        saved_path = sys.path[:]
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), saved_path))
        self.addCleanup(sys.modules.pop, module_name, None)
        loader = unittest.TestLoader()
        suite = loader.discover(str(self.directory))
        self.assertEqual(len(loader.errors), 1)
        result, report = self.collect(suite, loader_errors=loader.errors)
        self.assertEqual(len(result.errors), 1)
        self.assertFalse(report["complete"])
        self.assertEqual(report["suite_issues"][0]["kind"], "load_error")
        self.assertIn("loading sentinel", report["suite_issues"][0]["message"])
        self.assertIn("loading sentinel", self.stream.getvalue())
        self.assertEqual(report_exit_code(report), 2)

    def test_early_stop_does_not_claim_full_suite_completion(self):
        class EarlyStopSuite(unittest.TestSuite):
            def run(self, result, debug=False):
                for test in self:
                    test(result)
                    result.stop()
                    break
                return result

        suite = EarlyStopSuite([example_suite(lambda case: None), example_suite(lambda case: case.fail("must not run"))])
        result, report = self.collect(suite)
        self.assertEqual(result.testsRun, 1)
        self.assertFalse(report["complete"])
        self.assertEqual(report["suite_issues"][0]["kind"], "incomplete_run")
        self.assertEqual(report_exit_code(report), 2)

    def test_interruption_propagates_but_writes_incomplete_report(self):
        def body(case):
            raise KeyboardInterrupt()

        with self.assertRaises(KeyboardInterrupt):
            run_suite(example_suite(body), self.report_path, stream=self.stream)
        report = json.loads(self.report_path.read_text())
        self.assertFalse(report["complete"])
        self.assertEqual(report["tests"][0]["outcome"], "incomplete")
        self.assertEqual(report["suite_issues"][0]["exception_type"], "KeyboardInterrupt")
        self.assertEqual(report_exit_code(report), 2)

    def test_printed_json_is_only_program_output(self):
        fake = '{"schema_version": 99, "complete": true}'
        output = io.StringIO()
        with redirect_stdout(output):
            _, report = self.collect(example_suite(lambda case: print(fake)))
        self.assertEqual(output.getvalue(), fake + "\n")
        self.assertEqual(report["schema_version"], 1)
        self.assertNotIn(fake, self.report_path.read_text())

    def test_existing_report_is_rejected_before_running_the_suite(self):
        self.report_path.write_text("old report\n")
        executed = []
        with self.assertRaises(FileExistsError):
            run_suite(example_suite(lambda case: executed.append(True)), self.report_path)
        self.assertEqual(executed, [])
        self.assertEqual(self.report_path.read_text(), "old report\n")

    def test_entrypoint_discovers_with_fixed_arguments_and_writes_separate_report(self):
        output = io.StringIO()
        with patch("harness.test_runner.unittest.TestLoader.discover", return_value=example_suite(lambda case: None)) as discover:
            with redirect_stderr(output):
                code = main(["--start-directory", "/demo/tests", "--top-level-directory", "/demo", "--report", str(self.report_path)])
        discover.assert_called_once_with("/demo/tests", top_level_dir="/demo")
        self.assertEqual(code, 0)
        self.assertIn("Ran 1 test", output.getvalue())
        self.assertEqual(json.loads(self.report_path.read_text())["tests"][0]["outcome"], "passed")

    def test_entrypoint_discovery_exception_is_unverified(self):
        output = io.StringIO()
        with patch("harness.test_runner.unittest.TestLoader.discover", side_effect=ImportError("not importable")):
            with redirect_stderr(output):
                code = main(["--start-directory", "/demo/tests", "--top-level-directory", "/demo", "--report", str(self.report_path)])
        report = json.loads(self.report_path.read_text())
        self.assertEqual(code, 2)
        self.assertFalse(report["complete"])
        self.assertIn("not importable", report["suite_issues"][0]["message"])


if __name__ == "__main__":
    unittest.main()
