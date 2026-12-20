"""The roadmap kept current (#235): closed tickets struck through, finished audits archived. Text only, offline."""
import unittest
from unittest import mock

from garden import dev_roadmap, roadmap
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


PRUNE_ROADMAP = """<a id="merges"></a>

## Where work merges

- A ticket merged into its branch stays open (#300 is an example in prose).

### Ready for master: from `cli_client`

- #253 (code coverage; PR ~~#254~~ merged)
- ~~#365~~ and ~~#319~~ (the roadmap tool)

<a id="next"></a>

## Your next actions

### Infrastructure

1. **~~#375~~** (the roadmap tool, into master)
2. **#376, then ~~#377~~** (one still open)
3. **Post the baseline** (no ticket to go by)

### cli_client

1. **The #145 chain, in this order**
   - ~~#258~~ (the test)
   - ~~#265~~ (`init`)
2. ~~#337~~: built (closed)
   with a continuation line
3. #340 (still open; mentions ~~#337~~ further on)

### Done since 2026-12-17

- ~~#330~~ merged

<a id="waiting"></a>

## Waiting on you

- #366 (stays: not a pruned section)

<a id="prs"></a>

## Open pull requests

**Infrastructure**

- ~~#375~~ (#365)
"""


class PruneTest(unittest.TestCase):
    """#378: what's merged or closed leaves the to-do lists; mentions elsewhere are only struck."""

    def setUp(self):
        self.closed = {365, 319, 375, 377, 258, 265, 337, 330, 300, 254}
        self.body, self.removed = roadmap.prune_closed(PRUNE_ROADMAP, self.closed)

    def test_items_whose_leading_tickets_are_all_closed_go(self):
        self.assertNotIn("the roadmap tool, into master", self.body)
        self.assertNotIn("~~#365~~ and ~~#319~~", self.body)
        self.assertNotIn("built (closed)", self.body)
        self.assertEqual(self.removed, [258, 265, 319, 337, 365, 375])

    def test_items_with_an_open_leading_ticket_or_none_stay(self):
        self.assertIn("**#376, then ~~#377~~** (one still open)", self.body)
        self.assertIn("**Post the baseline**", self.body)
        self.assertIn("#340 (still open; mentions ~~#337~~ further on)", self.body)
        self.assertIn("- #253 (code coverage", self.body)

    def test_sub_items_and_continuations_go_with_their_item(self):
        self.assertNotIn("with a continuation line", self.body)
        self.assertNotIn("(`init`)", self.body)
        self.assertIn("**The #145 chain, in this order**", self.body)

    def test_numbered_lists_are_renumbered(self):
        self.assertIn("1. **#376, then ~~#377~~**", self.body)
        self.assertIn("2. **Post the baseline**", self.body)
        self.assertIn("2. #340 (still open", self.body)

    def test_done_since_prose_and_other_sections_are_kept(self):
        self.assertIn("- ~~#330~~ merged", self.body)
        self.assertIn("(#300 is an example in prose)", self.body)
        self.assertIn("- #366 (stays: not a pruned section)", self.body)

    def test_an_emptied_group_says_none_open(self):
        self.assertIn("**Infrastructure**\n\n- (none open)", self.body)

    def test_a_second_run_changes_nothing(self):
        twice, removed = roadmap.prune_closed(self.body, self.closed)

        self.assertEqual(twice, self.body)
        self.assertEqual(removed, [])

    def test_leading_references(self):
        self.assertEqual(roadmap.leading_references("1. **#316, then #327** (see #400)"), [316, 327])
        self.assertEqual(roadmap.leading_references("14. #343, #344: the bundle, see #500"), [343, 344])
        self.assertEqual(roadmap.leading_references("- Post the baseline on #253: soon"), [253])
        self.assertEqual(roadmap.leading_references("2. **Answer the questions** (#322)"), [])


class CarriedIntoMasterTest(unittest.TestCase):
    """#415: what a client branch has and master doesn't leaves the to-do lists, and is listed apart, from git."""

    SUBJECTS = "\n".join([
        "Merge pull request #411 from hesco/issue-317-gh-auth",
        "Merge remote-tracking branch 'origin/master' into fix254",
        "Merge pull request #254 from hesco/issue-253-coverage",
        "Merge pull request #500 from hesco/tidy-docs",
    ])

    BODY = "\n".join([
        "<a id=\"next\"></a>",
        "## Your next actions",
        "1. **#411** (#317: gh-auth). Merge it.",
        "2. **#500** (docs).",
        "3. **#600** (still open).",
        "",
        "<a id=\"merges\"></a>",
        "## Where work merges",
        "- the rules",
        "",
        "### Carried into master by the next merge of `cli_client`",
        "",
        "- #1 (stale)",
        "",
        "---",
        "",
        "<a id=\"story\"></a>",
        "## User story",
    ])

    def test_merge_subjects_give_the_pull_request_and_its_branchs_ticket(self):
        self.assertEqual(roadmap.parse_merges(self.SUBJECTS), [(411, 317), (254, 253), (500, None)])

    def test_carried_tickets_and_pull_requests_leave_the_to_do_lists(self):
        carried = {"cli_client": roadmap.parse_merges(self.SUBJECTS)}
        new_body, removed = roadmap.prune_closed(self.BODY, roadmap.carried_numbers(carried))
        self.assertNotIn("#411", new_body.split("<a id=\"merges\">")[0])
        self.assertIn("#600", new_body)
        self.assertEqual(removed, [411, 500])

    def test_the_lists_of_what_master_waits_for_are_rebuilt_from_git(self):
        carried = {"cli_client": roadmap.parse_merges(self.SUBJECTS), "phone_client": [(362, 359), (None, 341)]}
        new_body = roadmap.rewrite_carried(self.BODY, carried)
        merges = new_body.split("<a id=\"merges\"></a>")[1].split("<a id=\"story\"></a>")[0]

        self.assertIn("- the rules", merges)
        self.assertNotIn("#1 (stale)", merges)
        self.assertIn("- #253 (in #254)\n- #317 (in #411)\n- #500 (no ticket)", merges)
        self.assertIn("### Carried into master by the next merge of `desktop_client`\n\n- (nothing yet)", merges)
        self.assertIn("- #341\n- #359 (in #362)", merges)
        self.assertTrue(merges.rstrip().endswith("---"))

    def test_an_empty_branch_empties_its_list(self):
        new_body = roadmap.rewrite_carried(self.BODY, {"cli_client": []})
        self.assertIn("next merge of `cli_client`\n\n- (nothing yet)", new_body)

    def test_without_git_prune_goes_on_and_says_why(self):
        said = []
        with mock.patch.object(roadmap, "carried_into_master", side_effect=GardenError("no git here")):
            new_body, removed = dev_roadmap.prune(81, self.BODY, closed={600}, write=False, waits_on_you=False,
                                                  say=said.append)
        self.assertEqual(removed, [600])
        self.assertIn("no git here", said[0])

class MoveBareTicketsTest(unittest.TestCase):
    """#419: an item of Your next actions led only by tickets that wait on no one but Claude moves to Claude's queue."""

    BODY = "\n".join([
        '<a id="next"></a>',
        "## Your next actions",
        "### Infrastructure",
        "1. **#416** (#415: a pull request).",
        "2. **#364** (curation, Claude's tooling first)",
        "   - its detail goes with it",
        "3. **Merge `cli_client` into master** when it has settled.",
        "4. **#500** (yours): read it.",
        "5. **#501** (a ticket with an open question).",
        "### desktop_client: the API",
        "1. **Curate photos for the shipped varieties (#364)**: its questions are answered.",
        '<a id="claude"></a>',
        "## Claude: working on now",
        "**Infrastructure**",
        "",
        "1. #246 (data provenance)",
        "",
        "**desktop_client: the week (#366)**",
        "",
        "- #101 (the API)",
        "",
        "---",
        '<a id="story"></a>',
    ])

    def setUp(self):
        self.new_body, self.moved = roadmap.move_bare_tickets(self.BODY, open_pull_requests={416},
                                                               open_question_tickets={501})
        self.next_actions = self.new_body.split('<a id="claude"></a>')[0]
        self.claude_queue = self.new_body.split('<a id="claude"></a>')[1]

    def test_a_bare_ticket_moves_with_its_detail_under_its_branch(self):
        self.assertNotIn("#364", self.next_actions)
        self.assertIn("1. #246 (data provenance)\n2. **#364** (curation, Claude's tooling first)\n"
                      "   - its detail goes with it", self.claude_queue)

    def test_a_bold_title_names_its_ticket(self):
        self.assertIn("- #101 (the API)\n- **Curate photos for the shipped varieties (#364)**", self.claude_queue)
        self.assertEqual([364, 364], self.moved)

    def test_pull_requests_questions_yours_and_plain_steps_stay(self):
        for kept in ("**#416**", "**Merge `cli_client` into master**", "**#500** (yours)", "**#501**"):
            self.assertIn(kept, self.next_actions)

    def test_a_group_left_empty_says_so_and_the_rest_are_renumbered(self):
        self.assertIn("2. **Merge `cli_client` into master**", self.next_actions)
        self.assertIn("### desktop_client: the API\n\n- (none open)", self.next_actions)

    def test_without_a_claude_section_nothing_moves(self):
        body = self.BODY.split('<a id="claude"></a>')[0]
        self.assertEqual((body, []), roadmap.move_bare_tickets(body, set(), set()))


class StrikeDependenciesTest(unittest.TestCase):
    """#422: an open pull request's dependency lines strike what's merged; the rest of its description is left."""

    BODY = "\n".join([
        "Closes #391. Stacked on #404: merge #395, #401 and #404 first.",
        "",
        "## Stacked",
        "",
        "Merge #362, then ~~#395~~, first.",
        "",
        "## What's in it",
        "",
        "Builds on #362's menu.",
    ])

    def test_dependency_lines_strike_whats_closed(self):
        new_body, struck = roadmap.strike_dependencies(self.BODY, {362, 395, 401})
        self.assertIn("Stacked on #404: merge ~~#395~~, ~~#401~~ and #404 first.", new_body)
        self.assertIn("Merge ~~#362~~, then ~~#395~~, first.", new_body)
        self.assertEqual([362, 395, 401], struck)

    def test_the_rest_of_the_description_is_left(self):
        new_body, struck = roadmap.strike_dependencies(self.BODY, {362, 395, 401})
        self.assertIn("Builds on #362's menu.", new_body)

    def test_a_second_run_changes_nothing(self):
        once, struck = roadmap.strike_dependencies(self.BODY, {362, 395, 401})
        self.assertEqual((once, []), roadmap.strike_dependencies(once, {362, 395, 401}))

    def test_each_open_pull_request_is_saved_only_when_something_was_struck(self):
        saved = []
        pull_requests = [{"number": 401, "body": "Merge #362, then #395, first."},
                         {"number": 404, "body": "Merge #401 first."}]
        with mock.patch.object(roadmap, "set_pull_request_body", lambda number, body: saved.append((number, body))):
            changes = dev_roadmap.strike_pull_request_dependencies({362, 395}, pull_requests)
        self.assertEqual([(401, [362, 395])], changes)
        self.assertEqual([(401, "Merge ~~#362~~, then ~~#395~~, first.")], saved)
