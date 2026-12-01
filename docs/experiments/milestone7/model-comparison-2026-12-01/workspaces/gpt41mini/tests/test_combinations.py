"""Visible combinations behavior tests; execute only in the isolated runner.

The existing public module is tested directly to require reusable math behavior;
CLI subprocesses require command dispatch too. No implementation is supplied.
"""

from pathlib import Path
import subprocess
import sys
import unittest

import calculator


DEMO_SCRIPT = Path(__file__).resolve().parents[1] / "factorial.py"


class TestCombinationsFunction(unittest.TestCase):
    def calculate(self, n, k):
        operation = getattr(calculator, "combinations", None)
        self.assertTrue(callable(operation), "Expose a reusable combinations function in the math component.")
        return operation(n, k)

    def test_choose_nothing_from_empty_set(self):
        self.assertEqual(self.calculate(0, 0), 1)

    def test_choose_nothing(self):
        self.assertEqual(self.calculate(8, 0), 1)

    def test_choose_everything(self):
        self.assertEqual(self.calculate(8, 8), 1)

    def test_choose_one_item(self):
        self.assertEqual(self.calculate(8, 1), 8)

    def test_five_choose_two(self):
        self.assertEqual(self.calculate(5, 2), 10)

    def test_six_choose_three(self):
        self.assertEqual(self.calculate(6, 3), 20)

    def test_complementary_choices_have_same_count(self):
        self.assertEqual(self.calculate(10, 3), 120)
        self.assertEqual(self.calculate(10, 7), 120)

    def test_large_result_is_an_exact_integer(self):
        result = self.calculate(100, 50)
        self.assertIs(type(result), int)
        self.assertEqual(result, 100891344545564193334812497256)

    def test_more_items_than_available_has_no_selections(self):
        self.assertEqual(self.calculate(4, 5), 0)


class TestCombinationsCLI(unittest.TestCase):
    def invoke(self, *arguments):
        return subprocess.run(
            [sys.executable, "-I", "-B", str(DEMO_SCRIPT), "combinations", *arguments],
            capture_output=True, text=True, timeout=2,
        )

    def assert_success(self, arguments, expected):
        result = self.invoke(*arguments)
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(result.stdout, f"{expected}\n")
        self.assertEqual(result.stderr, "")

    def assert_rejected(self, arguments, message):
        result = self.invoke(*arguments)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, message + "\n")

    def assert_usage(self, arguments):
        result = self.invoke(*arguments)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("usage:", result.stderr.lower())

    def test_five_choose_two(self):
        self.assert_success(["5", "2"], 10)





    def test_more_items_than_available(self):
        self.assert_success(["4", "5"], 0)




    def test_negative_selection_is_rejected(self):
        self.assert_rejected(["5", "-1"], "Argument must be non-negative")

    def test_text_total_is_rejected(self):
        self.assert_rejected(["abc", "2"], "Argument must be an integer")






    def test_extra_argument_has_usage(self):
        self.assert_usage(["5", "2", "extra"])


if __name__ == "__main__":
    unittest.main()
