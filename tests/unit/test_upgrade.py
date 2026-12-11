"""garden upgrade check and backup (#151): version tags, the install kind, a stand-in repository, the backup."""
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from garden import upgrade   # noqa: E402


def make_stand_in(folder, tags):
    """A bare repository with the given tags, standing in for GitHub."""
    bare = os.path.join(folder, "stand-in.git")
    work = os.path.join(folder, "work")
    subprocess.run(["git", "init", "-q", "--bare", bare], check=True)
    subprocess.run(["git", "init", "-q", work], check=True)
    subprocess.run(["git", "-C", work, "-c", "user.email=t@example.org", "-c", "user.name=t", "commit", "-q",
                    "--allow-empty", "-m", "x"], check=True)
    for tag in tags:
        subprocess.run(["git", "-C", work, "tag", tag], check=True)
    subprocess.run(["git", "-C", work, "push", "-q", bare, "--tags"], check=True, capture_output=True)
    return bare


class VersionTest(unittest.TestCase):
    def test_version_tags_sort_as_numbers(self):
        self.assertEqual(upgrade.version_key("0.9.0") < upgrade.version_key("0.10.0"), True)
        self.assertEqual(upgrade.version_key("v1.2"), (1, 2))
        self.assertIsNone(upgrade.version_key("not-a-version"))

    def test_the_current_version_is_the_tag_this_copy_is_on_or_past(self):
        self.assertEqual(upgrade.current_version("0.52.0"), "0.52.0")
        self.assertEqual(upgrade.current_version("0.52.0-3-gabc1234-dirty"), "0.52.0")

    def test_install_kinds(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(upgrade.install_kind(folder), "release")
            os.mkdir(os.path.join(folder, ".git"))
            self.assertEqual(upgrade.install_kind(folder), "git")
        self.assertEqual(upgrade.install_kind("/usr/lib/garden"), "package")


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.source = make_stand_in(self.folder, ["0.51.0", "0.52.0", "0.53.0", "0.54.0", "nightly"])

    def tearDown(self):
        subprocess.run(["rm", "-rf", self.folder])

    def check(self, **options):
        return upgrade.check(source=self.source, code_root=ROOT, described="0.52.0-2-gabc1234", **options)

    def test_the_latest_newer_version(self):
        found = self.check()
        self.assertTrue(found["checked"])
        self.assertEqual((found["newer"], found["latest"]), (["0.54.0"], "0.54.0"))

    def test_all_newer_versions_oldest_first(self):
        self.assertEqual(self.check(all_versions=True)["newer"], ["0.53.0", "0.54.0"])

    def test_the_latest_already(self):
        found = upgrade.check(source=self.source, code_root=ROOT, described="0.54.0")
        self.assertEqual((found["checked"], found["newer"], found["latest"]), (True, [], None))

    def test_no_answer_is_a_note_not_an_error(self):
        found = upgrade.check(source="https://garden-upgrade-test.invalid/x.git", code_root=ROOT,
                              described="0.52.0", timeout=1)
        self.assertFalse(found["checked"])
        self.assertIn("couldn't check", found["note"])

    def test_a_release_install_says_where_to_look(self):
        with tempfile.TemporaryDirectory() as release:
            found = upgrade.check(source=self.source, code_root=release, described="0.52.0")
        self.assertFalse(found["checked"])
        self.assertIn(upgrade.RELEASES_PAGE, found["note"])


class BackupTest(unittest.TestCase):
    def test_the_database_and_the_text_without_earlier_backups(self):
        with tempfile.TemporaryDirectory() as folder:
            root = os.path.join(folder, "data")
            for relative in ("crops/varieties.csv", "local/plan/plantings.csv", "local/backup/old.tar.gz",
                             "local/out/report.pdf"):
                os.makedirs(os.path.dirname(os.path.join(root, relative)), exist_ok=True)
                open(os.path.join(root, relative), "w").close()
            saved = upgrade.backup(root)
            self.assertIsNone(saved["database"])                # no database yet: nothing to copy
            with tarfile.open(saved["text"]) as archive:
                names = archive.getnames()
            self.assertIn("data/crops/varieties.csv", names)
            self.assertIn("data/local/plan/plantings.csv", names)
            self.assertFalse([name for name in names if "local/backup" in name or "local/out" in name])


if __name__ == "__main__":
    unittest.main()
