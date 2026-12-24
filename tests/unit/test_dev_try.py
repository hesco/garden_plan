"""`garden dev try` (#176, ported from scripts/garden-try, #130): checked without making a try (that needs a venv and
the PR's code; 0176_dev_try.t makes one). It refuses a bad number with a message, says what an installed garden can't
do, re-enters a try made earlier, warns before nesting, reports a missing or broken env file, compares a try with its
pull request's head, and --clean keeps the try you are in and the tries other checkouts made (#156)."""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import dev_try, paths                               # noqa: E402
from garden.cli import OK, USAGE, NOTHING                # noqa: E402

GIT_IDENTITY = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@example.org", "GIT_CONFIG_NOSYSTEM": "1"}


class Said:
    """Stands in for the command's output: keeps what it was told."""

    def __init__(self):
        self.lines = []

    def info(self, *parts):
        self.lines.append(" ".join(str(part) for part in parts))

    err = info

    def text(self):
        return "\n".join(self.lines)


def arguments(**given):
    values = dict(pr=None, empty=False, new=False, no_shell=True, ref=None, clean=False, clean_all=False,
                  dry_run=False)
    values.update(given)
    return argparse.Namespace(**values)


def git(folder, *command):
    return subprocess.run(["git", "-C", folder] + list(command), check=True, capture_output=True, text=True,
                          env=dict(os.environ, **GIT_IDENTITY)).stdout.strip()


def repository_with_a_pull_request(folder):
    """A checkout whose origin (a bare repository) has refs/pull/7/head, as GitHub's would."""
    origin, checkout = os.path.join(folder, "origin.git"), os.path.join(folder, "checkout")
    subprocess.run(["git", "init", "-q", "--bare", origin], check=True)
    subprocess.run(["git", "init", "-q", "-b", "master", checkout], check=True)
    with open(os.path.join(checkout, "README.md"), "w") as readme:
        readme.write("garden\n")
    git(checkout, "add", "README.md")
    git(checkout, "commit", "-qm", "first")
    git(checkout, "remote", "add", "origin", origin)
    git(checkout, "push", "-q", "origin", "HEAD:refs/heads/master", "HEAD:refs/pull/7/head")
    return checkout, origin


class ArgumentsTest(unittest.TestCase):
    def test_no_pr_says_how(self):
        said = Said()
        self.assertEqual(dev_try.run(arguments(), said), USAGE)
        self.assertIn("which pull request? garden dev try N", said.text())

    def test_a_mistyped_number_is_refused_with_a_message(self):
        said = Said()
        self.assertEqual(dev_try.run(arguments(pr="abc"), said), USAGE)
        self.assertIn("'abc' is not a pull request number", said.text())

    def test_an_installed_garden_says_it_needs_a_checkout(self):
        said = Said()
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"GARDEN_REPO": folder}):
            self.assertEqual(dev_try.run(arguments(pr="7"), said), NOTHING)
        self.assertIn("needs a git checkout of garden: git clone https://github.com/hesco/garden_plan", said.text())


class ExistingTryTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.checkout, self.origin = repository_with_a_pull_request(self.folder)
        self.root = os.path.join(self.folder, "tries")
        self.try_folder = os.path.join(self.root, "garden-try-7-abcd")
        os.makedirs(self.try_folder)
        git(self.checkout, "worktree", "add", "-q", os.path.join(self.try_folder, "code"), "-b", "try-7-abcd")
        environment = {"GARDEN_REPO": self.checkout, "GARDEN_TRY_ROOT": self.root}
        self.environment = mock.patch.dict(os.environ, environment)
        self.environment.start()
        self.addCleanup(self.environment.stop)
        os.environ.pop("GARDEN_TRY_PR", None)

    def write_env(self, text):
        with open(os.path.join(self.try_folder, "env"), "w") as env_file:
            env_file.write(text)

    def test_it_is_reentered_without_setup_and_compared_with_the_pull_request(self):
        self.write_env("export GARDEN_TRY_PR=7\n")
        said = Said()
        self.assertEqual(dev_try.run(arguments(pr="7"), said), OK)
        self.assertIn("the try for #7 made earlier: %s" % self.try_folder, said.text())
        self.assertIn("#7's head: current", said.text())

    def test_a_pull_request_that_moved_on_is_reported(self):
        self.write_env("export GARDEN_TRY_PR=7\n")
        with open(os.path.join(self.checkout, "README.md"), "a") as readme:
            readme.write("more\n")
        git(self.checkout, "commit", "-qam", "second")
        git(self.checkout, "push", "-q", "origin", "HEAD:refs/pull/7/head")
        said = Said()
        dev_try.run(arguments(pr="7"), said)
        self.assertIn("#7 has new commits since this try", said.text())
        self.assertIn("garden dev try 7 --new", said.text())
        self.assertTrue(dev_try.freshness(self.checkout, self.try_folder, "7")["stale"])

    def test_a_missing_env_file_says_how_to_start_again(self):
        said = Said()
        self.assertEqual(dev_try.run(arguments(pr="7"), said), USAGE)
        self.assertIn("garden dev try 7 --new", said.text())

    def test_a_broken_env_file_is_reported(self):
        if not shutil.which("bash"):
            self.skipTest("no bash to parse the env file")
        self.write_env("if then fi (\n")
        said = Said()
        self.assertEqual(dev_try.run(arguments(pr="7"), said), USAGE)
        self.assertIn("does not parse", said.text())

    def test_inside_a_try_shell_it_warns_before_nesting(self):
        self.write_env("export GARDEN_TRY_PR=7\n")
        said = Said()
        with mock.patch.dict(os.environ, {"GARDEN_TRY_PR": "5"}):
            dev_try.run(arguments(pr="7"), said)
        self.assertIn("you're inside try #5's shell", said.text())

    def test_clean_keeps_the_try_you_are_in_and_other_checkouts_tries(self):
        with open(os.path.join(self.try_folder, "repository"), "w") as record:
            record.write(self.checkout + "\n")
        elsewhere = os.path.join(self.root, "garden-try-8-efgh")
        os.makedirs(elsewhere)
        with open(os.path.join(elsewhere, "repository"), "w") as record:
            record.write("/somewhere/else\n")
        with mock.patch.dict(os.environ, {"GARDEN_TRY_FOLDER": self.try_folder}):
            result = dev_try.clean(self.checkout, self.root)
        self.assertEqual(result["kept_current"], self.try_folder)
        self.assertEqual(result["kept_other"], [elsewhere])
        self.assertEqual(result["removed"], [])


class EnvFileTest(unittest.TestCase):
    def test_the_shell_marks_its_prompt_and_checks_which_garden(self):
        text = dev_try.env_text("/tmp/garden-try-7-x", "7", "/home/someone", None)
        self.assertIn('PS1="(try #7) $PS1"', text)
        self.assertIn("which garden", text)
        self.assertIn("found=$(type -P garden)", text)            # the program, not the shell function (#266)
        self.assertIn("/tmp/garden-try-7-x/venv/bin/garden", text)
        self.assertIn('HISTFILE="/home/someone/.garden_try_history"', text)

    def test_the_try_garden_is_open_in_the_whole_shell(self):
        text = dev_try.env_text("/tmp/garden-try-7-x", "7", "/home/someone", None)

        self.assertIn('export GARDEN_OPEN="/tmp/garden-try-7-x/garden"', text)
        self.assertIn('export GARDEN_OPEN_NAME="try #7"', text)

    def test_from_the_checkout_garden_finds_the_try_garden(self):
        with tempfile.TemporaryDirectory() as folder:
            try_garden = os.path.join(folder, "garden")
            checkout = os.path.join(folder, "code")
            os.makedirs(try_garden)
            os.makedirs(checkout)
            open(os.path.join(try_garden, "garden.toml"), "w").close()
            environment = {"GARDEN_OPEN": try_garden, "GARDEN_OPEN_NAME": "try #7", "HOME": folder}

            with mock.patch.dict(os.environ, environment, clear=False):
                os.environ.pop("GARDEN_HOME", None)
                data_folder, workspace, how = paths.resolve(cwd=checkout)

        self.assertEqual(workspace, try_garden)
        self.assertIn("open in this shell", how)

    def test_an_empty_garden_uses_the_example_site(self):
        with mock.patch.object(dev_try, "run_garden") as run_garden:
            dev_try.make_garden("/tmp/garden-try-7-x", "/tmp/garden-try-7-x/venv", True, lambda line: None)
        self.assertIn("66044", run_garden.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
