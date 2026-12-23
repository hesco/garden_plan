"""add_seed was cut from cli_client (#512): its carried list holds only what came in after, not cli_client's work again."""

import os
import subprocess
import tempfile
import unittest

from garden import roadmap


def git(folder, *arguments):
    subprocess.run(["git", "-C", folder] + list(arguments), check=True, capture_output=True,
                   env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.org",
                            GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.org"))


def merge_a_ticket(folder, into, ticket, pull_request):
    branch = "issue-%d-work" % ticket
    git(folder, "checkout", "-q", "-b", branch, into)
    git(folder, "commit", "-q", "--allow-empty", "-m", "work on #%d" % ticket)
    git(folder, "checkout", "-q", into)
    git(folder, "merge", "-q", "--no-ff", branch, "-m", "Merge pull request #%d from hesco/%s" % (pull_request, branch))


class AddSeedCarriedTest(unittest.TestCase):

    def setUp(self):
        self.upstream = tempfile.mkdtemp()
        git(self.upstream, "init", "-q", "-b", "master")
        git(self.upstream, "commit", "-q", "--allow-empty", "-m", "start")

        for branch in ("cli_client", "desktop_client", "phone_client"):
            git(self.upstream, "branch", branch, "master")
        merge_a_ticket(self.upstream, "cli_client", 10, 11)

        git(self.upstream, "branch", "add_seed", "cli_client")
        merge_a_ticket(self.upstream, "add_seed", 20, 21)

        self.clone = tempfile.mkdtemp()
        subprocess.run(["git", "clone", "-q", self.upstream, self.clone], check=True, capture_output=True)

    def test_add_seed_lists_only_its_own_work(self):
        carried = roadmap.carried_into_master(self.clone)

        self.assertEqual(carried["cli_client"], [(11, 10)])
        self.assertEqual(carried["add_seed"], [(21, 20)])


if __name__ == "__main__":
    unittest.main()
