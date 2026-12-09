"""#24: a garden is a git repository of its own; `garden save` commits it and, when asked, pushes it."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import cli, doctor, gitrepo                     # noqa: E402
from test_data import run                                   # noqa: E402

IDENTITY = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org"}


def git(folder, *arguments):
    return subprocess.run(["git", "-C", folder] + list(arguments), capture_output=True, text=True, check=True).stdout


class ScratchGarden:
    """A garden in a temporary folder, with its own HOME and a git identity."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="garden-git-"))
        home = os.path.join(self.tmp, "home")
        os.makedirs(home)
        environment = dict(IDENTITY, HOME=home, XDG_CONFIG_HOME=os.path.join(home, ".config"),
                           GIT_CONFIG_NOSYSTEM="1")
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("GARDEN_HOME", None)
        os.environ.pop("GIT_CONFIG_GLOBAL", None)        # garden-try points this at your real ~/.gitconfig; the tests
                                                         # need git to see only the empty HOME above
        self.workspace = os.path.join(self.tmp, "garden")
        self.data = os.path.join(self.workspace, "data")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def init(self, *extra):
        code, out, err = run("init", self.workspace, "--non-interactive", "--no-default", "--no-link", *extra)
        self.assertEqual(code, 0, out + err)
        return out

    def save(self, *extra):
        return run("--data-dir", self.data, "save", *extra)


@unittest.skipUnless(gitrepo.available(), "needs git")
class WorkspaceGitTest(ScratchGarden, unittest.TestCase):

    def test_init_makes_a_repository_with_a_first_commit(self):
        out = self.init()
        self.assertIn("first commit", out)
        self.assertTrue(gitrepo.is_own_repository(self.workspace))
        tracked = git(self.workspace, "ls-files").split()
        self.assertIn("garden.toml", tracked)
        self.assertIn("data/local/plan/settings.csv", tracked)
        self.assertNotIn("data/local/garden.sqlite", tracked, "the database is made from the text")
        self.assertEqual(gitrepo.changed_files(self.workspace), [])

    def test_save_commits_the_whole_garden(self):
        self.init()
        code, _, _ = self.save()
        self.assertEqual(code, cli.NOTHING, "nothing changed since init")
        code, out, err = run("--data-dir", self.data, "plant", "enable", "Kale (variety TBD)", "-y")
        self.assertEqual(code, 0, out + err)
        code, out, err = self.save("-m", "kale")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Committed in %s" % self.workspace, out)
        self.assertEqual(git(self.workspace, "log", "-1", "--format=%s").strip(), "kale")
        self.assertIn("data/local/plan/plantings.csv", git(self.workspace, "show", "--name-only", "--format="))

    def test_push_when_asked_and_never_forced(self):
        self.init()
        remote = os.path.join(self.tmp, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", remote], check=True)
        git(self.workspace, "remote", "add", "origin", remote)
        self.assertEqual(run("--data-dir", self.data, "config", "set", "save.push", "true")[0], 0)
        code, out, err = self.save("-m", "push on")
        self.assertIn("pushed", out, out + err)
        self.assertIn("push on", git(remote, "log", "--format=%s"))

        # someone else pushed meanwhile: the push is refused and reported, not forced
        other = os.path.join(self.tmp, "other")
        subprocess.run(["git", "clone", "-q", remote, other], check=True)
        with open(os.path.join(other, "note.txt"), "w") as note:
            note.write("from elsewhere\n")
        git(other, "add", "note.txt")
        git(other, "commit", "-q", "-m", "elsewhere")
        git(other, "push", "-q", "origin", "HEAD")
        run("--data-dir", self.data, "plant", "enable", "Kale (variety TBD)", "-y")
        code, out, err = self.save("-m", "local change")
        self.assertIn("push to origin failed", out)
        self.assertIn("pull --rebase", out)
        self.assertIn("elsewhere", git(remote, "log", "-1", "--format=%s"), "the remote was not overwritten")

    def test_no_git(self):
        out = self.init("--no-git")
        self.assertIn("[save] git = false", out)
        self.assertFalse(gitrepo.is_own_repository(self.workspace))
        code, out, err = self.save()
        self.assertIn(code, (0, cli.NOTHING), out + err)
        self.assertNotIn("Committed in", out)

    def test_init_without_an_identity_says_how_to_set_one(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            for name in IDENTITY:
                os.environ.pop(name)
            out = self.init()
        self.assertIn("git config --global user.name", out)
        self.assertTrue(gitrepo.is_own_repository(self.workspace))

    def test_doctor_reports_uncommitted_work(self):
        self.init()
        with open(os.path.join(self.workspace, "notes.txt"), "w") as notes:
            notes.write("seed swap on Saturday\n")
        findings = doctor.Findings()
        doctor._workspace_git(findings, self.data)
        self.assertEqual([(finding.level, finding.how_to_fix) for finding in findings], [("warn", "garden save")])


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(gitrepo.available(), "needs git")
class SaveApiTest(ScratchGarden, unittest.TestCase):
    """#52: `save.save()` is the endpoint a GUI calls; it returns what happened instead of printing it."""

    def test_save_returns_its_commit(self):
        from garden import save
        self.init()
        result = save.save(self.data, message="from the API")
        self.assertEqual(result.committed, [])
        self.assertIn("Nothing to commit", " ".join(result.messages))

        code, out, err = run("--data-dir", self.data, "-y", "plant", "enable", "Kale 'Dwarf Siberian'")
        self.assertEqual(code, 0, out + err)
        result = save.save(self.data, message="from the API")
        self.assertEqual(len(result.committed), 1)
        self.assertTrue(result.committed[0].endswith("from the API"))
        self.assertIn("local/plan/plantings.csv", result.dumped)

    def test_dry_run_changes_nothing(self):
        from garden import save
        self.init()
        before = git(self.workspace, "rev-parse", "HEAD")
        result = save.save(self.data, dry_run=True)
        self.assertEqual(git(self.workspace, "rev-parse", "HEAD"), before)
        self.assertEqual((result.committed, result.archived), ([], None))
