"""#151 step 4: download, verify, switch and refresh (garden/upgrading.py). Stdlib only; never the network, never the
real ~/.cache or ~/.backups."""
import io
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import upgrading                             # noqa: E402
from garden.db import GardenError                        # noqa: E402

PRICES_HEADER = ("ord,variety,wholesale_price_usd,wholesale_unit_lb,wholesale_source,retail_price_usd,retail_unit_lb,"
                 "retail_source,farmers_market_price_usd,farmers_market_unit_lb,farmers_market_source,notes\n")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as text_file:
        text_file.write(text)


def prices(folder, arugula, basil):
    write(os.path.join(folder, "crops", "market_prices.csv"), PRICES_HEADER +
          "20,Arugula (variety TBD),%s,3,,,,,,,,\n40,Basil (variety TBD),%s,1,,,,,,,,\n" % (arugula, basil))


def release(folder, version, checksum_line=None):
    """A release archive garden_plan-V.tar.gz holding garden_plan-V/garden/__init__.py, and (optionally) a SHA256SUMS."""
    archive = os.path.join(folder, "garden_plan-%s.tar.gz" % version)
    with tarfile.open(archive, "w:gz") as tar:
        content = b"VERSION = %r\n" % version.encode()
        info = tarfile.TarInfo("garden_plan-%s/garden/__init__.py" % version)
        info.size = len(content)
        tar.addfile(info, io.BytesIO(content))
    digest = upgrading.sha256_of(archive)
    if checksum_line is not None:
        write(os.path.join(folder, "SHA256SUMS"), checksum_line.format(digest=digest, name=os.path.basename(archive)))
    return archive


class DirectionTest(unittest.TestCase):
    def test_upgrade_downgrade_or_none(self):
        self.assertEqual(upgrading.direction("0.62.0", "0.63.0"), "upgrade")
        self.assertEqual(upgrading.direction("0.62.0", "0.61.0"), "downgrade")
        self.assertEqual(upgrading.direction("0.62.0", "0.62.0"), "none")
        self.assertEqual(upgrading.direction("0.63.0-rc1", "0.63.0"), "upgrade", "a release follows its candidate")


class VerifyTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", self.folder]))

    def test_a_listed_digest_verifies(self):
        archive = release(self.folder, "1.0.0", "{digest}  {name}\n")
        with open(os.path.join(self.folder, "SHA256SUMS")) as sums_file:
            sums = sums_file.read()
        self.assertEqual(upgrading.verify(archive, "garden_plan-1.0.0.tar.gz", sums), (True, "verified against SHA256SUMS"))

    def test_another_digest_is_refused(self):
        archive = release(self.folder, "1.0.0")
        verified, note = upgrading.verify(archive, "garden_plan-1.0.0.tar.gz", "%s  garden_plan-1.0.0.tar.gz\n" % ("0" * 64))
        self.assertIs(verified, False)
        self.assertIn("doesn't match", note)

    def test_no_checksums_is_unverified_not_refused(self):
        archive = release(self.folder, "1.0.0")
        self.assertIsNone(upgrading.verify(archive, "garden_plan-1.0.0.tar.gz", None)[0])


class TarballTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", self.folder]))
        self.releases = os.path.join(self.folder, "releases")
        os.makedirs(self.releases)
        self.cache = mock.patch.object(upgrading, "cache_folder", return_value=os.path.join(self.folder, "cache"))
        self.cache.start()
        self.addCleanup(self.cache.stop)

    def test_download_verifies_then_keeps_the_archive(self):
        release(self.releases, "2.0.0", "{digest} *{name}\n")
        got = upgrading.download("2.0.0", "tarball", self.releases)
        self.assertTrue(got["verified"])
        self.assertTrue(os.path.exists(got["where"]))

    def test_a_tampered_download_is_removed(self):
        release(self.releases, "2.0.0", "%s  garden_plan-2.0.0.tar.gz\n" % ("f" * 64))
        with self.assertRaisesRegex(GardenError, "doesn't match"):
            upgrading.download("2.0.0", "tarball", self.releases)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "cache", "garden_plan-2.0.0.tar.gz")))

    def test_switch_unpacks_beside_and_keeps_the_previous_copy(self):
        code = os.path.join(self.folder, "garden-app")
        write(os.path.join(code, "garden", "__init__.py"), "VERSION = '1.0.0'\n")
        archive = release(self.releases, "2.0.0")
        previous = upgrading.switch_tarball(code, archive)
        for folder, expected in ((code, "2.0.0"), (previous, "1.0.0")):
            with open(os.path.join(folder, "garden", "__init__.py")) as module:
                self.assertIn(expected, module.read())

    def test_a_release_base_is_a_folder_or_github(self):
        self.assertEqual(upgrading.release_base(self.releases, "2.0.0"), self.releases)
        self.assertEqual(upgrading.release_base("https://github.com/hesco/garden_plan", "2.0.0"),
                         "https://github.com/hesco/garden_plan/releases/download/2.0.0")


class RefreshSharedTest(unittest.TestCase):
    def test_the_projects_changes_arrive_and_the_gardeners_are_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            old, new, garden = (os.path.join(folder, name) for name in ("old", "new", "garden"))
            prices(old, 20, 6.75)
            prices(new, 22, 7.25)                       # the project changed both
            prices(garden, 25, 6.75)                    # the gardener changed arugula
            result = upgrading.refresh_shared(garden, old, new)
            with open(os.path.join(garden, "crops", "market_prices.csv")) as prices_file:
                text = prices_file.read()
        self.assertIn("Basil (variety TBD),7.25", text)
        self.assertIn("Arugula (variety TBD),25", text)
        self.assertEqual(result["applied"], {"market_prices": 1})
        self.assertEqual(len(result["conflicts"]), 1)
        self.assertIn("Arugula", result["conflicts"][0])


class CheckoutStateTest(unittest.TestCase):
    def setUp(self):
        self.repository = tempfile.mkdtemp()
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", self.repository]))
        environment = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x", GIT_COMMITTER_NAME="t",
                           GIT_COMMITTER_EMAIL="t@x", GIT_CONFIG_NOSYSTEM="1")
        self.git = lambda *arguments: subprocess.run(["git", "-C", self.repository] + list(arguments), check=True,
                                                     capture_output=True, env=environment)
        self.git("init", "-q", "-b", "master")
        write(os.path.join(self.repository, "README.md"), "garden\n")
        self.git("add", "README.md")
        self.git("commit", "-qm", "first")
        self.git("tag", "1.0.0")

    def test_clean_on_master_or_at_a_tag_is_movable(self):
        self.assertTrue(upgrading.checkout_state(self.repository)["movable"])
        self.git("checkout", "-q", "1.0.0")
        self.assertTrue(upgrading.checkout_state(self.repository)["movable"])

    def test_local_changes_or_another_branch_are_left_alone_with_a_recipe(self):
        write(os.path.join(self.repository, "README.md"), "changed\n")
        state = upgrading.checkout_state(self.repository)
        self.assertFalse(state["movable"])
        self.assertIn("git stash push -u", "\n".join(upgrading.keep_changes_recipe(self.repository, state, "1.1.0")))

        self.git("checkout", "-q", "README.md")
        self.git("switch", "-q", "-c", "feature")
        state = upgrading.checkout_state(self.repository)
        self.assertEqual(state["why"], "the checkout is on branch feature, not master")
        self.assertIn("git switch master", "\n".join(upgrading.keep_changes_recipe(self.repository, state, "1.1.0")))


if __name__ == "__main__":
    unittest.main()
