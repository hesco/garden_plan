"""#489: the menu in four groups (Garden, Reports, Docs, Support), with Alt-key shortcuts and coming-soon items."""
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, feedback, webview, window_gardens  # noqa: E402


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

    def test_five_groups_each_with_its_alt_key(self):
        titles = re.findall(r"class='menu-title'[^>]*aria-keyshortcuts='(Alt\+[A-Z])'>(.*?)</button>", self.page)

        self.assertEqual([("Alt+F", "<u>F</u>ile"), ("Alt+G", "<u>G</u>arden"), ("Alt+R", "<u>R</u>eports"),
                          ("Alt+D", "<u>D</u>ocs"), ("Alt+S", "<u>S</u>upport")], titles)

    def test_a_closed_menu_shows_only_the_underlined_letter_and_an_open_one_the_whole_shortcut(self):
        titles = re.findall(r"class='menu-title'.*?</button>", self.page)

        self.assertFalse(any("<kbd>" in title for title in titles))
        self.assertIn('<a id="nav-journal" href="/journal">Journal</a><kbd>Alt-G J</kbd>', self.group("g"))

    def test_each_group_lists_its_items_in_order_with_their_keys(self):
        garden = re.findall(r"<li data-key='(\w)'", self.group("g"))
        reports = re.findall(r"<li data-key='(\w)'", self.group("r"))

        self.assertEqual(list("gpjhwsu"), garden)
        self.assertEqual(list("rhws"), reports)
        self.assertIn('<a id="nav-weeks" href="/weeks">Harvest by Week</a><kbd>Alt-R W</kbd>', self.group("r"))
        self.assertIn('onclick="startTour(); return false;">Take the tour</a><kbd>Alt-D T</kbd>', self.group("d"))

    def test_items_not_built_yet_say_coming_soon(self):
        for label in ("Wish-list", "Upgrade", "Subscribe"):
            self.assertIn("<span class='soon'>%s (coming soon)</span>" % label, self.page)

    def test_index_and_contribute_open_in_the_window(self):
        self.assertIn('<a id="nav-index" href="/library/docs/INDEX.md">Index</a><kbd>Alt-D I</kbd>', self.group("d"))
        self.assertIn('<a id="nav-contribute" href="/library/docs/CONTRIBUTING.md">Contribute</a><kbd>Alt-S C</kbd>',
                      self.group("s"))

    def test_a_library_page_shows_in_the_window_with_the_menu_and_its_links_kept_inside(self):
        status, page = webview.render("/library/docs/INDEX.md", self.window)

        self.assertEqual(200, status)
        self.assertIn("<div class='menu' data-key='g'>", page)
        self.assertIn("href='/library/docs/app/README.md'", page)
        self.assertEqual(1, page.count("documentation</h1>"))

    def test_a_website_link_opens_in_the_browser_only_when_the_page_holds_it(self):
        page = webview.render("/library/docs/app/install.md", self.window)[1]
        address = re.findall(r"href='(https[^']*)' data-outside", page)[0]

        with mock.patch("webbrowser.open") as opened:
            status, answer = api.handle("POST", "/api/v1/library/open", self.window.data_folder, {},
                                        {"page": "docs/app/install.md", "url": address}, window=self.window)
            status_other, refused = api.handle("POST", "/api/v1/library/open", self.window.data_folder, {},
                                               {"page": "docs/app/install.md", "url": "https://example.invalid/"},
                                               window=self.window)

        self.assertEqual((200, address), (status, answer["opened"]))
        self.assertEqual([mock.call(address)], opened.call_args_list)
        self.assertEqual(400, status_other)

    def test_nothing_outside_the_library_is_shown(self):
        for path in ("/library/../garden/api.py", "/library/garden/api.py", "/library/docs/nothing.md"):
            self.assertEqual(404, webview.render(path, self.window)[0], path)

    def test_arrow_keys_move_through_an_open_menu_and_scroll_the_page_otherwise(self):
        page = webview.render("/", self.window)[1]

        self.assertIn("if (openGroup && MENU_ARROWS[key]) { event.preventDefault(); MENU_ARROWS[key](); return; }", page)
        for arrow in ("arrowdown", "arrowup", "arrowright", "arrowleft"):
            self.assertIn(arrow + ": function ()", page)
        self.assertIn(".menu-items li.menu-active {", page)

    def test_alt_left_goes_back_in_the_library_and_alt_right_forward(self):
        page = webview.render("/library/docs/INDEX.md", self.window)[1]

        self.assertIn('if (event.altKey && document.getElementById("library-page") && LIBRARY_HISTORY[key]) {', page)
        self.assertIn("arrowleft: function () { history.back(); }, arrowright: function () { history.forward(); }",
                      page)
        self.assertIn("Back</a> <kbd>Alt-←</kbd>", page)

    def test_the_library_is_read_before_any_garden_is_made(self):
        status, page = webview.render("/library/docs/INDEX.md", window_gardens.WindowGarden(None))

        self.assertEqual(200, status)
        self.assertIn("id='library-page'", page)

    def test_every_page_has_a_place_in_the_menu(self):
        for path in webview.PAGES:
            self.assertIn('href="%s"' % path, self.page, path)

    def test_the_keys_are_listened_for_and_listed(self):
        self.assertIn("if (event.altKey && key.length === 1) {", self.page)
        self.assertIn("Menus: Alt-F File · Alt-G Garden · Alt-R Reports · Alt-D Docs · Alt-S Support.<br>Keys: ", self.page)
        self.assertIn('else if (key === "o") { event.preventDefault(); window.location.href = "/gardens"; }', self.page)

    def test_file_holds_the_ctrl_keys_with_both_shortcuts_and_does_what_they_do(self):
        file_menu = self.group("f")

        self.assertEqual(list("osapq"), re.findall(r"<li data-key='(\w)'", file_menu))
        self.assertIn('onclick="closeMenu(); saveThePlan(); return false;">Save snapshot</a>'
                      "<kbd>Alt-F S / Ctrl-S</kbd>", file_menu)
        self.assertIn(">Save snapshot as</a><kbd>Alt-F A / Ctrl-Shift-S</kbd>", file_menu)
        self.assertIn("openNewGarden()", file_menu)
        self.assertIn("printTheReport()", file_menu)
        self.assertIn(">Quit Garden</a><kbd>Alt-F Q / Ctrl-Q</kbd>", file_menu)


if __name__ == "__main__":
    unittest.main()
