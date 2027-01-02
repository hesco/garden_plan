"""#496: what happened is chosen in two steps, a group then a kind, as the phone app does."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from garden import api, journal, journal_window, webview  # noqa: E402


class JournalGroupsTest(unittest.TestCase):

    def test_everyday_comes_first_then_gardens_groups_in_order(self):
        titles = [group["title"] for group in journal_window.entry_groups()]

        self.assertEqual(["Everyday", "The life of a planting", "Care", "Measurements", "The food",
                          "Buying and saving seed", "Notes"], titles)

    def test_everyday_holds_the_phones_kinds(self):
        everyday = journal_window.entry_groups()[0]["kinds"]

        self.assertEqual(["harvest", "direct-sow", "seed-start", "plant-out", "water", "note"], everyday)

    def test_every_kind_is_in_one_of_gardens_groups(self):
        in_groups = [name for group in journal_window.entry_groups()[1:] for name in group["kinds"]]

        self.assertEqual(sorted(journal.ENTRY_TYPES), sorted(in_groups))

    def test_the_api_gives_the_groups(self):
        status, groups = api.handle("GET", "/api/v1/journal/groups", None)

        self.assertEqual((200, journal_window.entry_groups()), (status, groups))

    def test_the_form_has_a_group_selector_and_the_kinds_by_name(self):
        with open(webview.__file__) as source:
            script = source.read()

        self.assertIn("<select id='journal-group' onchange='journalGroupChosen()'>", script)
        self.assertIn("option.textContent = name;", script)
        self.assertNotIn('kind.name + ": " + kind.help', script)


if __name__ == "__main__":
    unittest.main()
