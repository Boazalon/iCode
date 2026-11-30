"""Regression tests for the behavior preserved and verified in M3.

Run this suite only in the isolated demo container: importing factorial and
launching its CLI execute model-generated code. Input validation belongs to
the CLI; these tests do not introduce a new validation contract for factorial().
"""

from pathlib import Path
import subprocess
import sys
import unittest

from factorial import factorial


DEMO_SCRIPT = Path(__file__).resolve().parents[1] / "factorial.py"


class TestFactorialFunction(unittest.TestCase):
    def test_zero_returns_one(self):
        self.assertEqual(factorial(0), 1)

    def test_one_returns_one(self):
        self.assertEqual(factorial(1), 1)

    def test_two_includes_the_upper_bound(self):
        self.assertEqual(factorial(2), 2)

    def test_five_returns_120(self):
        self.assertEqual(factorial(5), 120)

    def test_six_returns_720(self):
        self.assertEqual(factorial(6), 720)

    def test_ten_returns_3628800(self):
        self.assertEqual(factorial(10), 3628800)


class DemoCLITestCase(unittest.TestCase):
    def assert_cli_result(self, arguments, *, stdout, stderr="", exit_code=0):
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(DEMO_SCRIPT), *arguments],
            capture_output=True,
            text=True,
            timeout=2,
        )
        self.assertEqual(result.returncode, exit_code, msg=result.stderr)
        self.assertEqual(result.stdout, stdout)
        self.assertEqual(result.stderr, stderr)


class TestFactorialCLI(DemoCLITestCase):
    def test_five_prints_only_120(self):
        self.assert_cli_result(["5"], stdout="120\n")

    def test_zero_prints_one(self):
        self.assert_cli_result(["0"], stdout="1\n")

    def test_six_prints_720(self):
        self.assert_cli_result(["6"], stdout="720\n")

    def test_explicit_plus_sign_is_preserved(self):
        self.assert_cli_result(["+5"], stdout="120\n")

    def test_verbose_after_number_prints_steps_then_result(self):
        self.assert_cli_result(
            ["5", "--verbose"],
            stdout="1 * 2 = 2\n2 * 3 = 6\n6 * 4 = 24\n24 * 5 = 120\n120\n",
        )

    def test_verbose_before_number_prints_steps_then_result(self):
        self.assert_cli_result(
            ["--verbose", "5"],
            stdout="1 * 2 = 2\n2 * 3 = 6\n6 * 4 = 24\n24 * 5 = 120\n120\n",
        )

    def test_verbose_zero_prints_one_without_steps(self):
        self.assert_cli_result(["0", "--verbose"], stdout="1\n")

    def test_verbose_one_prints_one_without_steps(self):
        self.assert_cli_result(["1", "--verbose"], stdout="1\n")

    def test_negative_input_is_rejected(self):
        self.assert_cli_result(
            ["-3"], stdout="", stderr="Argument must be non-negative\n", exit_code=1,
        )

    def test_text_input_is_rejected(self):
        self.assert_cli_result(
            ["abc"], stdout="", stderr="Argument must be an integer\n", exit_code=1,
        )

    def test_fractional_input_is_rejected(self):
        self.assert_cli_result(
            ["3.5"], stdout="", stderr="Argument must be an integer\n", exit_code=1,
        )

    def test_missing_input_is_rejected(self):
        self.assert_cli_result(
            [], stdout="",
            stderr="Usage: factorial.py <non-negative integer> [--verbose]\n",
            exit_code=1,
        )

    def test_extra_argument_is_rejected(self):
        self.assert_cli_result(
            ["5", "extra"], stdout="",
            stderr="Usage: factorial.py <non-negative integer> [--verbose]\n",
            exit_code=1,
        )

    def test_verbose_without_number_is_rejected(self):
        self.assert_cli_result(
            ["--verbose"], stdout="",
            stderr="Usage: factorial.py <non-negative integer> [--verbose]\n",
            exit_code=1,
        )


class TestRouteCountCLI(DemoCLITestCase):
    def test_zero_destinations_prints_one_route(self):
        self.assert_cli_result(["route-count", "0"], stdout="Possible routes: 1\n")

    def test_one_destination_prints_one_route(self):
        self.assert_cli_result(["route-count", "1"], stdout="Possible routes: 1\n")

    def test_three_destinations_prints_six_routes(self):
        self.assert_cli_result(["route-count", "3"], stdout="Possible routes: 6\n")

    def test_four_destinations_prints_24_routes(self):
        self.assert_cli_result(["route-count", "4"], stdout="Possible routes: 24\n")

    def test_six_destinations_prints_720_routes(self):
        self.assert_cli_result(["route-count", "6"], stdout="Possible routes: 720\n")

    def test_negative_input_is_rejected(self):
        self.assert_cli_result(
            ["route-count", "-1"], stdout="",
            stderr="Argument must be non-negative\n", exit_code=1,
        )

    def test_text_input_is_rejected(self):
        self.assert_cli_result(
            ["route-count", "abc"], stdout="",
            stderr="Argument must be an integer\n", exit_code=1,
        )

    def test_fractional_input_is_rejected(self):
        self.assert_cli_result(
            ["route-count", "3.5"], stdout="",
            stderr="Argument must be an integer\n", exit_code=1,
        )

    def test_missing_input_is_rejected(self):
        self.assert_cli_result(
            ["route-count"], stdout="",
            stderr="Usage: factorial.py route-count <non-negative integer>\n",
            exit_code=1,
        )

    def test_extra_argument_is_rejected(self):
        self.assert_cli_result(
            ["route-count", "4", "extra"], stdout="",
            stderr="Usage: factorial.py route-count <non-negative integer>\n",
            exit_code=1,
        )
