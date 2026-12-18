"""The roadmap kept current (#235): closed tickets struck through, finished audits archived. Text only, offline."""
import unittest

from garden import roadmap
from garden.db import GardenError

ROADMAP = """## ▶ Your next task

- #232 (short codes, #229): ready for review.
1. ~~#228~~: merged.

## 🗂️ Open tickets by kind (audit, 2026-12-12)

One filtered view: [cli bug](https://github.com/hesco/garden_plan/issues?q=label%3A%22pile%3A%20cli%20bug%22)

**Records and the garden log**
- #154 (part 1 merged: #228)

**Planning model**
- #212

## Later

- #183 (see `garden find #232`, and https://github.com/hesco/garden_plan/issues/232#issuecomment-1)
"""


class StrikeTest(unittest.TestCase):

    def test_closed_ones_are_struck_and_open_ones_left(self):
        body, struck = roadmap.strike_closed(ROADMAP, {232, 228})

        self.assertIn("- ~~#232~~ (short codes, #229)", body)
        self.assertIn("- #154 (part 1 merged: ~~#228~~)", body)
        self.assertEqual(struck, [228, 232])

    def test_code_addresses_and_struck_ones_are_left_alone(self):
        body, struck = roadmap.strike_closed(ROADMAP, {232, 228})

        self.assertIn("`garden find #232`", body)
        self.assertIn("issues/232#issuecomment-1", body)
        self.assertIn("1. ~~#228~~: merged.", body)
        self.assertNotIn("~~~~", body)

    def test_a_second_run_changes_nothing(self):
        once, struck_once = roadmap.strike_closed(ROADMAP, {232, 228})
        twice, struck_twice = roadmap.strike_closed(once, {232, 228})

        self.assertEqual(once, twice)
        self.assertEqual(struck_twice, [])

    def test_references_outside_code(self):
        self.assertEqual(roadmap.references(ROADMAP), {232, 229, 154, 228, 212, 183})


class ArchiveTest(unittest.TestCase):

    def test_a_section_runs_to_the_next_heading_of_its_level(self):
        section = roadmap.section_text(ROADMAP, "Open tickets by kind")

        self.assertTrue(section.startswith("## 🗂️ Open tickets by kind (audit, 2026-12-12)"))
        self.assertIn("- #212", section)
        self.assertNotIn("## Later", section)

    def test_a_bold_line_is_a_heading_below_the_markdown_ones(self):
        section = roadmap.section_text(ROADMAP, "records and the garden log")

        self.assertEqual(section, "**Records and the garden log**\n- #154 (part 1 merged: #228)")

    def test_archiving_leaves_one_line_pointing_to_the_ticket(self):
        body = roadmap.archive_section(ROADMAP, "Open tickets", 236, "2026-12-12")

        self.assertIn("**🗂️ Open tickets by kind (audit, 2026-12-12)**: archived to #236 on 2026-12-12.\n\n## Later",
                      body)
        self.assertNotIn("#212", body)
        self.assertIn("## ▶ Your next task", body)

    def test_the_archive_ticket_has_the_three_sections_and_the_text(self):
        section = roadmap.section_text(ROADMAP, "Open tickets")
        body = roadmap.archive_ticket_body("Open tickets by kind", section, "2026-12-12")

        for heading in ("## User story", "## Steps to reproduce", "## Anticipated acceptance tests"):
            self.assertIn(heading, body)
        self.assertIn(section, body)

    def test_an_unknown_or_ambiguous_heading_says_so(self):
        with self.assertRaises(GardenError) as unknown:
            roadmap.find_section(ROADMAP, "Nowhere")
        self.assertIn("Its headings: ▶ Your next task", str(unknown.exception))

        with self.assertRaises(GardenError) as ambiguous:
            roadmap.find_section(ROADMAP + "\n## Later still\n", "Lat")
        self.assertIn("is the start of 2 headings: Later; Later still. Say which.", str(ambiguous.exception))

        self.assertEqual(roadmap.find_section(ROADMAP + "\n## Later still\n", "Later")[0],   # an exact match wins
                         roadmap.find_section(ROADMAP, "Later")[0])


if __name__ == "__main__":
    unittest.main()
