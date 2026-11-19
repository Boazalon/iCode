import tempfile
import unittest

from harness.workspace import Workspace


class TestWorkspace(unittest.TestCase):

    def test_write_and_read_file(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Workspace(directory)

            workspace.write_file(
                "hello.py",
                'print("Hello World")\n'
            )

            content = workspace.read_file("hello.py")

            self.assertEqual(
                content,
                'print("Hello World")\n'
            )

    def test_prevent_writing_outside_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Workspace(directory)

            with self.assertRaises(ValueError):
                workspace.write_file(
                    "../outside.py",
                    "print('Unsafe')"
                )


if __name__ == "__main__":
    unittest.main()