"""Held-out input. Run on isolated evaluation copies after BOTH trials stop."""

from pathlib import Path
import subprocess
import sys
import unittest


class TestAcceptance(unittest.TestCase):
    def test_new_combinations_input(self):
        script = Path(__file__).resolve().parents[1] / "factorial.py"
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(script), "combinations", "+52", "+5"],
            capture_output=True, timeout=2,
        )
        self.assertEqual(result.returncode, 0, msg=repr(result.stderr))
        self.assertEqual(result.stdout, b"2598960\n")
        self.assertEqual(result.stderr, b"")


if __name__ == "__main__":
    unittest.main()
