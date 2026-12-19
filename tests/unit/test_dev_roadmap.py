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


WAITING_ROADMAP = """**Last updated:** 2026-12-18, 20:00 ET.

<a id="waiting"></a>

## 🔴 Waiting on you

Each has a **Questions on Design** section and is assigned to you.

**New today**

- #366 (the desktop epic: Q4)
- #336 (off-site backups: Q8)

**Samples and the report**

- #283 (samples grouped: Q2 to Q4)

<a id="tickets"></a>

## Open tickets

- #366 (stays here: only Waiting on you is rebuilt)
"""


def ticket(number, body, labels=(), assignees=("hesco",)):
    return {"number": number, "body": body, "labels": list(labels), "assignees": list(assignees)}


class WaitingTest(unittest.TestCase):
    """#365: Waiting on you holds exactly the tickets with an open question, and never an iOS ticket."""

    def test_open_questions_in_every_spelling(self):
        body = ("- [ ] **Q1.** short\n- [x] **Q2.** answered\n- [ ] **Q3. Where:** titled\n"
                "- [ ] **Q4 (from #85).** with a note\n- [ ] A plain acceptance test\n")

        self.assertEqual(roadmap.open_questions(body), ["Q1", "Q3", "Q4"])
        self.assertEqual(roadmap.answered_questions(body), ["Q2"])

    def test_answered_tickets_leave_and_new_ones_arrive_under_new_today(self):
        waiting = {336: ["Q8"], 283: ["Q2"], 373: ["Q1", "Q2"]}

        body, added, removed = roadmap.rewrite_waiting(WAITING_ROADMAP, waiting)

        self.assertEqual(added, [373])
        self.assertEqual(removed, [366])
        self.assertIn("**New today**\n\n- #373 (open: Q1, Q2)\n- #336 (off-site backups: Q8)", body)
        self.assertIn("- #283 (samples grouped: Q2 to Q4)", body)
        self.assertIn("- #366 (stays here: only Waiting on you is rebuilt)", body)

    def test_a_group_left_empty_loses_its_heading(self):
        body, _, removed = roadmap.rewrite_waiting(WAITING_ROADMAP, {366: ["Q4"], 336: ["Q8"]})

        self.assertEqual(removed, [283])
        self.assertNotIn("**Samples and the report**", body)
        self.assertNotIn("\n\n\n", body)

    def test_a_second_run_changes_nothing(self):
        waiting = {336: ["Q8"], 373: ["Q1"]}
        once, _, _ = roadmap.rewrite_waiting(WAITING_ROADMAP, waiting)
        twice, added, removed = roadmap.rewrite_waiting(once, waiting)

        self.assertEqual(once, twice)
        self.assertEqual((added, removed), ([], []))

    def test_no_new_today_group_is_made_when_needed(self):
        without = WAITING_ROADMAP.replace("**New today**\n\n- #366 (the desktop epic: Q4)\n- #336 (off-site backups: Q8)\n\n", "")

        body, added, _ = roadmap.rewrite_waiting(without, {283: ["Q2"], 400: ["Q1"]})

        self.assertEqual(added, [400])
        self.assertLess(body.index("**New today**"), body.index("**Samples and the report**"))

    def test_plan_assigns_unassigns_and_hides_ios(self):
        tickets = [
            ticket(366, "- [x] **Q1.** done\n- [x] **Q4.** done"),
            ticket(373, "- [ ] **Q1.** open", assignees=()),
            ticket(360, "- [ ] **Q1.** open", labels=["phone_client", "phone_client_ios"], assignees=()),
            ticket(359, "- [ ] **Q1.** open", labels=["phone_client_android", "phone_client_ios"]),
            ticket(200, "no questions at all", assignees=("hesco",)),
        ]

        planned = roadmap.plan_waiting(tickets)

        self.assertEqual(planned["waiting"], {373: ["Q1"]})
        self.assertEqual(planned["assign"], [373])
        self.assertEqual(planned["unassign"], [366])
        self.assertEqual(planned["both_labels"], [359])

    def test_last_updated_is_stamped(self):
        body = roadmap.stamp_updated(WAITING_ROADMAP, "2026-12-18, 23:59 ET")

        self.assertTrue(body.startswith("**Last updated:** 2026-12-18, 23:59 ET.\n"))

    def test_a_roadmap_without_the_anchor_says_so(self):
        with self.assertRaises(GardenError):
            roadmap.rewrite_waiting("## No anchor here\n", {})
