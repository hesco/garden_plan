"""scripts/garden-try: the throwaway environment for trying one PR. Checked without making one (that needs a fetch of
the PR from GitHub): the script parses, says how to use it, refuses a folder that isn't a clone, re-enters a try made
earlier, and fails with a message, from its own process, when a try's env file is missing or broken (#130)."""
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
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
        self.assertIn("the packages of the venv you", result.stdout)      # #132: Playwright for the report

    def test_no_pr_shows_usage_and_fails(self):
        result = garden_try()
        self.assertEqual(result.returncode, 2)
        self.assertIn("garden-try --clean", result.stdout)

    def test_refuses_a_folder_that_is_not_a_clone(self):
        with tempfile.TemporaryDirectory() as not_a_clone:
            result = garden_try("123", environment={"GARDEN_REPO": not_a_clone})
        self.assertEqual(result.returncode, 2)
        self.assertIn("not a git clone", result.stderr)


    def test_a_mistyped_pr_number_is_refused_with_usage(self):
        result = garden_try("ENV")
        self.assertEqual(result.returncode, 2)
        self.assertIn("'ENV' is not a pull request number", result.stderr)

    def test_an_unknown_option_is_refused(self):
        result = garden_try("99999", "--emtpy")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown option '--emtpy'", result.stderr)


class ExistingTryTest(unittest.TestCase):
    """A try folder made earlier for PR 99990-something, without fetching anything."""

    def setUp(self):
        self.try_folder = tempfile.mkdtemp(prefix="garden-try-99997-", dir="/tmp")

    def tearDown(self):
        shutil.rmtree(self.try_folder, ignore_errors=True)

    def write_env(self, text):
        with open(os.path.join(self.try_folder, "env"), "w") as env_file:
            env_file.write(text)

    def test_it_is_reused_without_setup(self):
        self.write_env('export HOME="%s/home"\n' % self.try_folder)
        result = garden_try("99997")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("the try for #99997 made earlier: %s" % self.try_folder, result.stdout)
        self.assertIn("Ready. Open its shell with:  garden-try 99997", result.stdout)    # no terminal: no shell
        self.assertNotIn("== PR #99997's code", result.stdout)

    def test_inside_a_try_shell_it_warns_before_nesting(self):
        self.write_env('export HOME="%s/home"\n' % self.try_folder)
        result = garden_try("99997", environment={"GARDEN_TRY_PR": "133"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("you're inside try #133's shell", result.stderr)
        self.assertIn("`exit` twice", result.stderr)

    def test_a_missing_env_file_is_reported(self):
        result = garden_try("99997")
        self.assertEqual(result.returncode, 2)
        self.assertIn("env is missing or unreadable", result.stderr)
        self.assertIn("garden-try 99997 --new", result.stderr)

    def test_a_broken_env_file_is_reported(self):
        self.write_env("if then fi (\n")
        result = garden_try("99997")
        self.assertEqual(result.returncode, 2)
        self.assertIn("does not parse", result.stderr)


if __name__ == "__main__":
    unittest.main()
