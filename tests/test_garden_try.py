"""scripts/garden-try: the throwaway environment for trying one PR. Checked without making one (that needs a fetch of
the PR from GitHub): the script parses, says how to use it, and refuses a folder that isn't a clone."""
import os
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "garden-try")


def garden_try(*arguments, environment=None):
    return subprocess.run(["sh", SCRIPT, *arguments], capture_output=True, text=True,
                          env=dict(os.environ, **(environment or {})))


class GardenTryTest(unittest.TestCase):
    def test_it_parses_and_is_executable(self):
        self.assertEqual(subprocess.run(["sh", "-n", SCRIPT]).returncode, 0)
        self.assertTrue(os.access(SCRIPT, os.X_OK))

    def test_help(self):
        result = garden_try("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("garden-try PR [--empty]", result.stdout)
        self.assertNotIn("set -eu", result.stdout)

    def test_no_pr_shows_usage_and_fails(self):
        result = garden_try()
        self.assertEqual(result.returncode, 2)
        self.assertIn("garden-try --clean", result.stdout)

    def test_refuses_a_folder_that_is_not_a_clone(self):
        with tempfile.TemporaryDirectory() as not_a_clone:
            result = garden_try("123", environment={"GARDEN_REPO": not_a_clone})
        self.assertEqual(result.returncode, 2)
        self.assertIn("not a git clone", result.stderr)


if __name__ == "__main__":
    unittest.main()
