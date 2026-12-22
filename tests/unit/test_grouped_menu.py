"""#489: the menu in four groups (Garden, Reports, Docs, Support), with Alt-key shortcuts and coming-soon items."""
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import feedback, webview, window_gardens  # noqa: E402


class GroupedMenuTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-489-")
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config"),
                       "USERPROFILE": self.home.name}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        for variable in ("GARDEN_HOME", "GARDEN_OPEN", "GARDEN_OPEN_NAME"):
            os.environ.pop(variable, None)
        self.window = window_gardens.WindowGarden(None)
        window_gardens.start_from_sample(self.window, "spring")
        self.page = webview.render("/shop", self.window)[1]

    def tearDown(self):
        self.home.cleanup()

    def group(self, key):
        return self.page.split("<div class='menu' data-key='%s'>" % key)[1].split("</ul></div>")[0]

    def test_four_groups_each_with_its_alt_key(self):
        titles = re.findall(r"class='menu-title'[^>]*>([^<]+) <kbd>(Alt-[A-Z])</kbd>", self.page)

        self.assertEqual([("Garden", "Alt-G"), ("Reports", "Alt-R"), ("Docs", "Alt-D"), ("Support", "Alt-S")], titles)

    def test_each_group_lists_its_items_in_order_with_their_keys(self):
        garden = re.findall(r"<li data-key='(\w)'", self.group("g"))
        reports = re.findall(r"<li data-key='(\w)'", self.group("r"))

        self.assertEqual(list("gpjhwsu"), garden)
        self.assertEqual(list("rhws"), reports)
        self.assertIn('<a id="nav-weeks" href="/weeks">By week</a><kbd>W</kbd>', self.group("r"))
        self.assertIn('onclick="startTour(); return false;">Take the tour</a><kbd>T</kbd>', self.group("d"))

    def test_items_not_built_yet_say_coming_soon(self):
        for label in ("Wish-list", "Upgrade", "Subscribe"):
            self.assertIn("<span class='soon'>%s (coming soon)</span>" % label, self.page)

    def test_index_and_contribute_open_on_github(self):
        self.assertIn("openElsewhere(&quot;index&quot;)", self.group("d"))
        self.assertIn("openElsewhere(&quot;contribute&quot;)", self.group("s"))
        self.assertTrue(feedback.ADDRESSES["index"].endswith("/docs/INDEX.md"))
        self.assertEqual(feedback.ADDRESSES["contribute"], feedback.open_option("contribute", opener=lambda url: None))

    def test_every_page_has_a_place_in_the_menu(self):
        for path in webview.PAGES:
            self.assertIn('href="%s"' % path, self.page, path)

    def test_the_keys_are_listened_for_and_listed(self):
        self.assertIn("if (event.altKey && key.length === 1) {", self.page)
        self.assertIn("Menus: Alt-G Garden · Alt-R Reports · Alt-D Docs · Alt-S Support.", self.page)


if __name__ == "__main__":
    unittest.main()
