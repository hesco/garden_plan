"""#317: `garden dev gh-auth` lets one try shell's gh use your own sign-in, until revoked."""
import os
import subprocess
import tempfile
import unittest

from garden import dev_gh_auth, dev_try


class GhAuthTest(unittest.TestCase):

    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.try_folder = os.path.join(self.work.name, "garden-try-999-x")
        os.makedirs(self.try_folder)
        self.gh_settings = os.path.join(self.work.name, "real_home", ".config", "gh")
        os.makedirs(self.gh_settings)

    def tearDown(self):
        self.work.cleanup()

    def write_env(self, follows=True):
        text = dev_try.env_text(self.try_folder, 999, os.path.join(self.work.name, "real_home"), "")
        if not follows:
            text = "\n".join(line for line in text.splitlines() if dev_try.GH_AUTH_HOOK not in line)
        with open(os.path.join(self.try_folder, "env"), "w", encoding="utf-8") as env_file:
            env_file.write(text)

    def test_grant_writes_the_settings_folder_and_status_reports_it(self):
        self.write_env()
        open(os.path.join(self.gh_settings, "hosts.yml"), "w").close()

        said = dev_gh_auth.change("grant", self.try_folder, self.gh_settings)

        self.assertEqual(dev_gh_auth.granted(self.try_folder), self.gh_settings)
        self.assertIn("until garden dev gh-auth revoke", said[0])
        self.assertEqual(len(said), 1)
        self.assertIn(self.gh_settings, dev_gh_auth.change("status", self.try_folder, self.gh_settings)[0])

    def test_revoke_removes_the_grant(self):
        self.write_env()
        dev_gh_auth.change("grant", self.try_folder, self.gh_settings)

        dev_gh_auth.change("revoke", self.try_folder, self.gh_settings)

        self.assertIsNone(dev_gh_auth.granted(self.try_folder))
        self.assertIn("no sign-in", dev_gh_auth.change("status", self.try_folder, self.gh_settings)[0])

    def test_no_sign_in_in_your_real_home_is_said(self):
        self.write_env()
        said = dev_gh_auth.change("grant", self.try_folder, self.gh_settings)
        self.assertTrue(any("run gh auth login in your own shell" in line for line in said))

    def test_outside_a_try_nothing_changes(self):
        said = dev_gh_auth.change("grant", None, self.gh_settings)
        self.assertIn("already uses your gh sign-in", said[0])
        self.assertFalse(os.path.exists(os.path.join(self.try_folder, dev_gh_auth.dev_try.GH_AUTH_FILE)))

    def test_a_try_made_before_gets_a_gh_stand_in_that_reads_the_grant(self):
        self.write_env(follows=False)
        try_bin = os.path.join(self.try_folder, "venv", "bin")
        real_bin = os.path.join(self.work.name, "real_bin")
        os.makedirs(try_bin)
        os.makedirs(real_bin)
        with open(os.path.join(real_bin, "gh"), "w") as real_gh:
            real_gh.write("#!/bin/sh\necho \"sees ${GH_CONFIG_DIR:-none}\"\n")
        os.chmod(os.path.join(real_bin, "gh"), 0o755)
        old_path = os.environ["PATH"]
        os.environ["PATH"] = try_bin + os.pathsep + real_bin + os.pathsep + old_path
        try:
            said = dev_gh_auth.change("grant", self.try_folder, self.gh_settings)
            seen = subprocess.run(["gh"], capture_output=True, text=True).stdout.strip()
            dev_gh_auth.change("revoke", self.try_folder, self.gh_settings)
            seen_after = subprocess.run(["gh"], capture_output=True, text=True, env=dict(os.environ, GH_CONFIG_DIR="")).stdout.strip()
        finally:
            os.environ["PATH"] = old_path

        self.assertEqual(seen, "sees " + self.gh_settings)
        self.assertEqual(seen_after, "sees none")
        self.assertTrue(any("hash -r" in line for line in said))

    def test_the_try_shell_follows_the_grant_at_every_prompt(self):
        text = dev_try.env_text(self.try_folder, 999, "/home/someone", "")
        self.assertIn('PROMPT_COMMAND="%s; ' % dev_try.GH_AUTH_HOOK, text)
        self.assertIn('export GARDEN_TRY_REAL_HOME="/home/someone"', text)


if __name__ == "__main__":
    unittest.main()
