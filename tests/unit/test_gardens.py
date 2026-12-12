"""#211: your gardens. The list in the per-user file, the default, a garden open in this shell (GARDEN_OPEN), and
which garden a command uses: --data-dir, GARDEN_HOME, the folder you're in, the open garden, the default."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import config, gardens, paths            # noqa: E402
from garden.db import GardenError                    # noqa: E402


class GardensTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config")}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        for variable in ("GARDEN_HOME", "GARDEN_OPEN", "GARDEN_OPEN_NAME"):
            os.environ.pop(variable, None)

    def garden(self, folder_name, name=None):
        folder = os.path.join(self.home.name, folder_name)
        os.makedirs(os.path.join(folder, "data"))
        config.write(os.path.join(folder, paths.CONFIG_NAME), {"garden": {"name": name} if name else {}})
        return folder

    def test_add_find_rename_and_forget(self):
        folder = self.garden("moms", "Mom's yard")

        self.assertEqual(gardens.add(folder), "moms_yard")
        self.assertEqual(gardens.find("Mom's yard")["folder"], folder)
        self.assertEqual(gardens.rename("moms_yard", "Mother's garden"), "mothers_garden")
        self.assertEqual(gardens.display_name(folder), "Mother's garden")
        self.assertEqual(gardens.forget("mothers_garden"), folder)
        self.assertTrue(os.path.isdir(folder), "forgetting leaves the folder")
        with self.assertRaises(GardenError):
            gardens.find("mothers_garden")

    def test_a_name_taken_by_another_folder_is_refused_with_the_way_out(self):
        gardens.add(self.garden("one", "Plot"))
        with self.assertRaises(GardenError) as refused:
            gardens.add(self.garden("two", "Plot"))
        self.assertIn("--name", str(refused.exception))

    def test_which_garden_a_command_uses(self):
        backyard, moms = self.garden("backyard"), self.garden("moms")
        gardens.add(backyard)
        gardens.add(moms)
        gardens.make_default("backyard")
        elsewhere = os.path.join(self.home.name, "elsewhere")
        os.makedirs(elsewhere)

        self.assertEqual(paths.resolve(cwd=elsewhere)[1], backyard)                  # the default
        with mock.patch.dict(os.environ, {"GARDEN_OPEN": moms}):
            self.assertEqual(paths.resolve(cwd=elsewhere)[1], moms)                  # open in this shell
            self.assertEqual(paths.resolve(cwd=backyard)[1], backyard)               # the folder you're in wins
            self.assertEqual(paths.resolve(os.path.join(backyard, "data"), cwd=elsewhere)[1], backyard)   # --data-dir

    def test_open_prints_shell_lines_quoted(self):
        folder = self.garden("it's here", "Odd")
        gardens.add(folder)
        self.assertEqual(gardens.open_commands("odd")[:2],
                         ["export GARDEN_OPEN='%s'" % folder.replace("'", "'\"'\"'"), "export GARDEN_OPEN_NAME='odd'"])
        self.assertEqual(gardens.open_commands("odd")[2:], gardens.PROMPT_LINES, "and the prompt, opened by hand too")


if __name__ == "__main__":
    unittest.main()
