"""#167: garden/identity.py, the name and email git needs to commit. Offline; needs git."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import identity                              # noqa: E402

# Everything that could give git an identity from outside the test's HOME: the identity variables, and the two other
# places git reads "global" settings from ($XDG_CONFIG_HOME/git/config, $GIT_CONFIG_GLOBAL).
GIT_IDENTITY_VARIABLES = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL",
                          "XDG_CONFIG_HOME", "GIT_CONFIG_GLOBAL")


@unittest.skipUnless(shutil.which("git"), "git not installed")
class IdentityTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="garden-identity-")
        self.addCleanup(shutil.rmtree, self.home)

        clean_environment = {name: value for name, value in os.environ.items() if name not in GIT_IDENTITY_VARIABLES}
        clean_environment.update(HOME=self.home, XDG_CONFIG_HOME=os.path.join(self.home, ".config"),
                                 GIT_CONFIG_NOSYSTEM="1")
        environment = mock.patch.dict(os.environ, clean_environment, clear=True)
        environment.start()
        self.addCleanup(environment.stop)

        self.repository = os.path.join(self.home, "plan")
        subprocess.run(["git", "init", "-q", self.repository], check=True)

    def test_missing_both_without_any_config(self):
        self.assertEqual(identity.missing(self.repository), ["name", "email"])

    def test_nothing_missing_when_the_environment_gives_it(self):
        with mock.patch.dict(os.environ, {name: "x" for name in GIT_IDENTITY_VARIABLES[:4]}):
            self.assertEqual(identity.missing(self.repository), [])

    def test_global_config_counts(self):
        subprocess.run(["git", "config", "--global", "user.name", "Known"], check=True)
        self.assertEqual(identity.missing(self.repository), ["email"])

    def test_saved_to_the_repository_not_globally(self):
        identity.save(self.repository, "Ada Lovelace", "ada@example.org", "garden")

        self.assertEqual(identity.configured(self.repository), ("Ada Lovelace", "ada@example.org"))
        self.assertEqual(identity.missing(self.repository), [])
        self.assertFalse(os.path.exists(os.path.join(self.home, ".gitconfig")))

    def test_saved_globally_when_asked(self):
        identity.save(self.repository, "Ada Lovelace", "ada@example.org", "global")

        self.assertEqual(identity.missing(self.repository), [])
        global_email = subprocess.run(["git", "config", "--global", "user.email"], capture_output=True, text=True)
        self.assertEqual(global_email.stdout.strip(), "ada@example.org")
        local_email = subprocess.run(["git", "-C", self.repository, "config", "--local", "user.email"],
                                     capture_output=True, text=True)
        self.assertEqual(local_email.stdout.strip(), "")

    def test_email_suggested_from_the_environment(self):
        with mock.patch.dict(os.environ, {"EMAIL": "gardener@example.org"}):
            self.assertEqual(identity.default_email(), "gardener@example.org")

    def test_defaults_are_never_empty(self):
        self.assertTrue(identity.default_name())
        self.assertRegex(identity.default_email(), r"^[^@\s]+@[^@\s]+$")


if __name__ == "__main__":
    unittest.main()
