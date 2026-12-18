"""GitHub needs a sign-in (#317): the message says how to recover, in a try shell and out of one."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import github  # noqa: E402


class SignInHelpTest(unittest.TestCase):
    def setUp(self):
        self.real_home = tempfile.mkdtemp()
        self.your_gh_settings = os.path.join(self.real_home, ".config", "gh")

    def try_shell(self):
        return {"GARDEN_TRY_PR": "236", "GIT_CONFIG_GLOBAL": os.path.join(self.real_home, ".gitconfig")}

    def test_in_a_try_with_your_gh_sign_in_it_gives_the_line_that_uses_it(self):
        os.makedirs(self.your_gh_settings)

        message = github.sign_in_help(self.try_shell())

        self.assertIn('export GH_CONFIG_DIR="%s"' % self.your_gh_settings, message)
        self.assertIn("gh auth status", message)

    def test_in_a_try_without_one_it_says_to_sign_in_from_your_own_shell(self):
        message = github.sign_in_help(self.try_shell())

        self.assertIn("Sign in from your own shell instead (exit first): gh auth login", message)
        self.assertIn("garden dev try 236", message)

    def test_everywhere_it_says_how_to_use_a_token_unseen(self):
        for environ in ({}, self.try_shell()):
            message = github.sign_in_help(environ)

            self.assertIn("https://github.com/settings/personal-access-tokens", message)
            self.assertIn("read -rs GITHUB_TOKEN", message)
            self.assertIn("export GITHUB_TOKEN", message)

    def test_outside_a_try_it_says_nothing_about_tries(self):
        message = github.sign_in_help({})

        self.assertNotIn("try", message.replace("entry", ""))
        self.assertIn("gh auth login", message)


if __name__ == "__main__":
    unittest.main()
