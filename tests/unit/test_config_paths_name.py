"""#208: `garden config paths NAME` and `--json` come from config_paths.named_paths(): every name, its path, and the
next step when the path isn't there yet."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import config_paths                          # noqa: E402


class NamedPathsTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config"),
                       "XDG_CACHE_HOME": os.path.join(self.home.name, ".cache")}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("GARDEN_HOME", None)

    def test_every_name_in_order_with_a_path_or_the_next_step(self):
        data = os.path.join(self.home.name, "garden", "data")
        os.makedirs(os.path.join(data, "local"))

        named = config_paths.named_paths(data)

        self.assertEqual(list(named), list(config_paths.NAMES))
        self.assertEqual(named["data"]["path"], data)
        self.assertEqual(named["data_local"]["path"], os.path.join(data, "local"))
        self.assertIsNone(named["data"]["missing"])
        self.assertEqual(named["data"]["chosen_by"], "--data-dir")

    def test_a_path_not_there_yet_says_the_next_step(self):
        named = config_paths.named_paths(os.path.join(self.home.name, "nowhere", "data"))

        self.assertIn("garden init", named["data"]["missing"])
        self.assertIn("garden upgrade backup", named["backups"]["missing"])
        self.assertIsNone(named["workspace"]["path"])
        self.assertIn("garden init", named["workspace"]["missing"])
        self.assertTrue(all(named[name]["path"] for name in named if name.startswith("recommended_")))


if __name__ == "__main__":
    unittest.main()
