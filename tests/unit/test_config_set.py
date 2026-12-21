"""#145: `garden config set`'s logic as two functions any client can call: preview_settings_change says what a change
does, apply_settings_change writes it. Here, a garden.toml without a plan yet (test_reanchor covers a plan moving)."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import config, config_set                    # noqa: E402


class SettingsChangeTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="garden-config-set-")
        self.addCleanup(shutil.rmtree, self.folder)
        self.config_path = os.path.join(self.folder, "garden.toml")
        config.write(self.config_path, config.set_({}, "site.zone", "6b"))

    def test_a_preview_lists_each_change_and_writes_nothing(self):
        settings = config.read(self.config_path)

        preview = config_set.preview_settings_change(self.config_path, settings, {"site.zone": "7a"})

        self.assertEqual(preview["changes"], [{"key": "site.zone", "old": "6b", "new": "7a"}])
        self.assertIsNone(preview["plan"])
        self.assertFalse(preview["moves_anything"])
        self.assertEqual(config.get(config.read(self.config_path), "site.zone"), "6b")

    def test_applying_the_preview_writes_garden_toml(self):
        settings = config.read(self.config_path)
        preview = config_set.preview_settings_change(self.config_path, settings, {"site.zone": "7a"})

        written = config_set.apply_settings_change(settings, preview)

        self.assertEqual(written, [])
        self.assertEqual(config.get(config.read(self.config_path), "site.zone"), "7a")


if __name__ == "__main__":
    unittest.main()
