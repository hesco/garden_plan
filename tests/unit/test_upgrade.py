"""garden upgrade check and backup (#151): version tags, the install kind, a stand-in repository, the backup."""
import datetime
import os
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from garden import upgrade   # noqa: E402
from garden.db import GardenError   # noqa: E402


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
        self.assertEqual(upgrade.parse_tag("v1.2")["numbers"], (1, 2))
        self.assertIsNone(upgrade.version_key("not-a-version"))

    def test_the_current_version_is_the_tag_this_copy_is_on_or_past(self):
        self.assertEqual(upgrade.current_version("0.52.0"), "0.52.0")
        self.assertEqual(upgrade.current_version("0.52.0-3-gabc1234-dirty"), "0.52.0")

    def test_install_kinds(self):
        """#151 Q2: a .git folder is a checkout; files a package manager owns are a package; else a tarball."""
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(upgrade.install_kind(folder), "tarball")
            os.mkdir(os.path.join(folder, ".git"))
            self.assertEqual(upgrade.install_kind(folder), "git")

    def test_pre_releases_sort_before_their_release(self):
        tags = ["0.53.0", "0.53.0-alpha1", "0.53.0-rc1", "0.53.0-beta.2", "0.52.0", "0.54.0-rc1"]
        self.assertEqual(sorted(tags, key=upgrade.version_key),
                         ["0.52.0", "0.53.0-alpha1", "0.53.0-beta.2", "0.53.0-rc1", "0.53.0", "0.54.0-rc1"])

    def test_release_candidates_of_a_pre_release(self):
        """#216: 0.76.0-alpha-rc01 is a candidate for the alpha: before it, after 0.75.0, on the alpha channel."""
        self.assertEqual(upgrade.parse_tag("0.76.0-alpha-rc01"),
                         {"numbers": (0, 76, 0), "stage": "alpha", "number": 0, "candidate": 1})
        tags = ["0.76.0", "0.76.0-alpha", "0.76.0-alpha-rc02", "0.76.0-beta", "0.76.0-alpha1", "0.76.0-alpha-rc01",
                "0.76.0-alpha1-rc1", "0.75.0", "0.76.0-rc1"]
        self.assertEqual(sorted(tags, key=upgrade.version_key),
                         ["0.75.0", "0.76.0-alpha-rc01", "0.76.0-alpha-rc02", "0.76.0-alpha", "0.76.0-alpha1-rc1",
                          "0.76.0-alpha1", "0.76.0-beta", "0.76.0-rc1", "0.76.0"])
        self.assertFalse(upgrade.in_channel("0.76.0-alpha-rc01", "stable"))
        self.assertTrue(upgrade.in_channel("0.76.0-alpha-rc01", "alpha"))
        self.assertEqual(upgrade.current_version("0.76.0-alpha-rc01-3-gabc1234-dirty"), "0.76.0-alpha-rc01")

    def test_each_channel_offers_its_stage_and_the_more_stable_ones(self):
        tags = ["0.53.0", "0.53.0-rc1", "0.53.0-beta1", "0.53.0-alpha1", "nightly"]
        offered = {channel: [tag for tag in tags if upgrade.in_channel(tag, channel)] for channel in upgrade.CHANNELS}
        self.assertEqual(offered["stable"], ["0.53.0"])
        self.assertEqual(offered["rc"], ["0.53.0", "0.53.0-rc1"])
        self.assertEqual(offered["alpha"], ["0.53.0", "0.53.0-rc1", "0.53.0-beta1", "0.53.0-alpha1"])
        self.assertEqual(offered["all"], offered["alpha"])        # every version tag; nightly isn't one

    def test_github_sources_in_every_form(self):
        for source in ("https://github.com/hesco/garden_plan", "https://github.com/hesco/garden_plan.git",
                       "git@github.com:hesco/garden_plan.git"):
            self.assertEqual(upgrade.github_repository(source), "hesco/garden_plan")
        self.assertIsNone(upgrade.github_repository("/tmp/stand-in.git"))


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

    def test_a_tarball_install_checks_its_source_too(self):
        with tempfile.TemporaryDirectory() as tarball:
            found = upgrade.check(source=self.source, code_root=tarball, described="0.52.0")
        self.assertEqual((found["kind"], found["checked"], found["latest"]), ("tarball", True, "0.54.0"))


class NotesTest(unittest.TestCase):
    """#151 Q6: release notes, the diff link and the pull requests, from a stand-in with a merged pull request."""

    def test_notes_and_pull_requests_from_a_local_repository(self):
        with tempfile.TemporaryDirectory() as folder:
            bare = os.path.join(folder, "stand-in.git")
            work = os.path.join(folder, "work")
            run = lambda *arguments: subprocess.run(["git", "-C", work, "-c", "user.email=t@example.org",
                                                     "-c", "user.name=t", *arguments], check=True, capture_output=True)
            subprocess.run(["git", "init", "-q", "--bare", bare], check=True)
            subprocess.run(["git", "init", "-q", "-b", "master", work], check=True)
            run("commit", "--allow-empty", "-m", "start")
            run("tag", "0.52.0")
            run("checkout", "-q", "-b", "feature")
            run("commit", "--allow-empty", "-m", "work")
            run("checkout", "-q", "master")
            run("merge", "-q", "--no-ff", "feature", "-m", "Merge pull request #158 from hesco/upgrade\n\nUpgrade check")
            run("tag", "-a", "0.53.0", "-m", "Upgrades you can check for.")
            run("push", "-q", bare, "--tags")
            entry = upgrade.release_notes(bare, "0.53.0", "0.52.0")
        self.assertEqual(entry["notes"], "Upgrades you can check for.")
        self.assertEqual([(pull["number"], pull["title"]) for pull in entry["pulls"]], [(158, "Upgrade check")])
        self.assertIsNone(entry["diff_url"])           # a local stand-in has no GitHub page to diff on


class CacheTest(unittest.TestCase):
    """#151 Q8: how often doctor checks again, and an answer from another channel doesn't count."""

    def test_due_by_frequency(self):
        import datetime
        now = datetime.datetime(2026, 12, 9, 12, 0)
        yesterday = {"checked_at": "2026-12-08T11:00:00"}
        self.assertTrue(upgrade.due("daily", yesterday, now))
        self.assertFalse(upgrade.due("weekly", yesterday, now))
        self.assertFalse(upgrade.due("never", None, now))
        self.assertFalse(upgrade.due("manually", None, now))
        self.assertTrue(upgrade.due("monthly", None, now))

    def test_an_answer_on_another_channel_says_nothing_about_this_one(self):
        self.assertFalse(upgrade.answers_the_same_question({"channel": "beta"}, "stable", None))
        self.assertTrue(upgrade.answers_the_same_question({"channel": "stable", "source": "x"}, "stable", None))
        self.assertFalse(upgrade.answers_the_same_question({"channel": "stable", "source": "x"}, "stable", "y"))


class BackupTest(unittest.TestCase):
    def test_the_database_and_the_text_without_earlier_backups(self):
        with tempfile.TemporaryDirectory() as folder:
            root = os.path.join(folder, "data")
            for relative in ("crops/varieties.csv", "local/plan/plantings.csv", "local/backup/old.tar.gz",
                             "local/out/report.pdf"):
                os.makedirs(os.path.dirname(os.path.join(root, relative)), exist_ok=True)
                open(os.path.join(root, relative), "w").close()
            saved = upgrade.backup(root, os.path.join(folder, "backups"))   # never the real ~/.backups
            self.assertIsNone(saved["database"])                # no database yet: nothing to copy
            with tarfile.open(saved["text"]) as archive:
                names = archive.getnames()
            self.assertIn("data/crops/varieties.csv", names)
            self.assertIn("data/local/plan/plantings.csv", names)
            self.assertFalse([name for name in names if "local/backup" in name or "local/out" in name])


    def test_names_say_garden_version_and_schema_and_never_collide(self):
        with tempfile.TemporaryDirectory() as folder:
            root = os.path.join(folder, "kitchen", "data")
            os.makedirs(os.path.join(root, "local"))
            connection = sqlite3.connect(os.path.join(root, "local", "garden.sqlite"))
            connection.execute("PRAGMA user_version = 3")
            connection.close()
            backups = os.path.join(folder, "backups")
            moment = datetime.datetime(2027, 3, 1, 9, 30, 5)
            first = upgrade.backup(root, backups, now=moment, described="0.62.0")
            second = upgrade.backup(root, backups, now=moment, described="0.62.0")

            self.assertEqual(os.path.basename(first["database"]),
                             "garden.kitchen.v0.62.0.schema3.20270301-093005.before-upgrade.sqlite")
            self.assertEqual(os.path.dirname(first["database"]), os.path.join(backups, "2027", "03"))
            self.assertIn(".20270301-093005-2.", second["database"], "a second backup in the same second gets a counter")
            entries = upgrade.list_backups(backups, "kitchen")
            self.assertEqual(len(upgrade.backup_sets(entries)), 2)
            self.assertEqual({(entry["version"], entry["schema"]) for entry in entries}, {("0.62.0", 3)})

    def test_purge_keeps_the_newest_of_each_garden_and_ignores_other_files(self):
        with tempfile.TemporaryDirectory() as backups:
            day = os.path.join(backups, "2027", "03")
            os.makedirs(day)
            for garden, times in (("kitchen", ("20270301-090000", "20270301-100000", "20270301-110000")),
                                  ("patio", ("20270301-090000",))):
                for stamp in times:
                    for kind in ("sqlite", "text.tar.gz"):
                        name = "garden.%s.v0.62.0.schema3.%s.before-upgrade.%s" % (garden, stamp, kind)
                        open(os.path.join(day, name), "w").close()
            open(os.path.join(day, "notes.txt"), "w").close()       # not garden's: never listed, never purged

            entries = upgrade.list_backups(backups)
            doomed = upgrade.backups_to_purge(entries, keep=2)
            self.assertEqual({(entry["garden"], entry["stamp"]) for entry in doomed}, {("kitchen", "20270301-090000")})
            upgrade.remove_backups(doomed)
            self.assertEqual(len(upgrade.backup_sets(upgrade.list_backups(backups))), 3)
            self.assertTrue(os.path.exists(os.path.join(day, "notes.txt")))
            self.assertEqual(upgrade.disk_use(backups)[0], 3)

    def test_the_tenth_backup_in_a_second_sorts_after_the_ninth_and_empty_folders_go(self):
        with tempfile.TemporaryDirectory() as backups:
            month = os.path.join(backups, "2027", "03")
            os.makedirs(month)
            for stamp in ("20270301-090000-9", "20270301-090000-10"):
                open(os.path.join(month, "garden.kitchen.v1.schema3.%s.before-upgrade.sqlite" % stamp), "w").close()
            entries = upgrade.list_backups(backups)
            self.assertEqual([entry["stamp"] for entry in entries], ["20270301-090000-10", "20270301-090000-9"])
            self.assertEqual(entries[0]["day"], "2027-03-01")
            upgrade.remove_backups(entries)
            self.assertEqual(os.listdir(backups), [], "the emptied month and year folders are removed too")

    def test_the_backup_folder_expands_home(self):
        self.assertEqual(upgrade.backup_dir("~/b"), os.path.join(os.path.expanduser("~"), "b"))
        self.assertTrue(upgrade.backup_dir(None).endswith(os.path.join(".backups", "garden")))


if __name__ == "__main__":
    unittest.main()


class SettingsTest(unittest.TestCase):
    """#145: the upgrade settings from plain arguments, so a GUI can ask for them without a command line."""

    def test_outside_a_garden_the_defaults(self):
        with mock.patch("garden.config.locate", side_effect=GardenError("no garden")):
            self.assertEqual(upgrade.configured_channel(), upgrade.DEFAULT_CHANNEL)
            self.assertEqual(upgrade.configured_backup_dir(), upgrade.DEFAULT_BACKUP_DIR)

    def test_the_gardens_settings(self):
        settings = {"upgrade": {"channel": "rc", "backup_dir": "/srv/backups"}}
        with mock.patch("garden.config.locate", return_value=("garden.toml", settings)):
            self.assertEqual(upgrade.configured_channel("/garden/data"), "rc")
            self.assertEqual(upgrade.configured_backup_dir(None, "/garden/data"), "/srv/backups")

    def test_a_folder_chosen_wins(self):
        self.assertEqual(upgrade.configured_backup_dir("/chosen"), "/chosen")
