"""Harvest by Week's Add bags and Add all these bags (#354): many plantings' bags set at once, and the database left
whole: only the plantings named change, no row is added or lost, no key is doubled, SQLite's checks pass. On the 2027
fixture, whose plan has plantings at 0 bags to offer (the sample gardens enable all of theirs)."""

import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from garden import api, db, plan_by_week, webview
from garden.db import GardenError

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ODS = os.path.join(ROOT, "tests", "fixtures", "garden_plan_2027.ods")

PLANTING_KEY = ("species_variety", "planting_id", "row_type", "planting_number")


class GapBagsTest(unittest.TestCase):

    def setUp(self):
        home = tempfile.mkdtemp()
        self.environment = mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home})
        self.environment.start()
        self.data_folder = os.path.join(home, "garden", "data")
        os.makedirs(self.data_folder)
        command = [sys.executable, "-m", "garden", "--data-dir", self.data_folder, "data", "import-ods", ODS, "-y", "-q"]
        subprocess.run(command, cwd=ROOT, check=True, capture_output=True, env=dict(os.environ))
        self.offered = self.offered_plantings()

    def tearDown(self):
        self.environment.stop()

    def offered_plantings(self):
        """The planting_ids Harvest by Week offers to fill its hungry weeks, in order, each once."""
        found = []
        for run in plan_by_week.gaps_view(self.data_folder)["runs"]:
            for candidate in run.candidates[:4]:
                if not candidate.too_late and candidate.planting_id not in found:
                    found.append(candidate.planting_id)
        return found

    def plantings_table(self):
        """{key: bags_to_plant} for every row of plantings, read straight from the database file."""
        connection = sqlite3.connect(db.db_path(self.data_folder))
        try:
            columns = ", ".join(PLANTING_KEY)
            return {tuple(row[:4]): row[4] for row in
                    connection.execute("SELECT %s, bags_to_plant FROM plantings" % columns)}
        finally:
            connection.close()

    def sqlite_checks(self):
        connection = sqlite3.connect(db.db_path(self.data_folder))
        try:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
            doubled = connection.execute(
                "SELECT %s, COUNT(*) FROM plantings GROUP BY %s HAVING COUNT(*) > 1"
                % (", ".join(PLANTING_KEY), ", ".join(PLANTING_KEY))).fetchall()
        finally:
            connection.close()
        return integrity, foreign_keys, doubled

    def add_all(self, plantings):
        return api.set_many_planting_bags(self.data_folder, {}, {"plantings": plantings})

    def test_the_sample_offers_plantings_to_fill_its_hungry_weeks(self):
        self.assertGreaterEqual(len(self.offered), 2)

    def test_add_all_sets_each_named_planting_and_nothing_else(self):
        before = self.plantings_table()
        wanted = {planting_id: 2 + index for index, planting_id in enumerate(self.offered[:3])}

        answer = self.add_all([{"planting_id": planting_id, "bags": bags} for planting_id, bags in wanted.items()])

        after = self.plantings_table()
        self.assertEqual(len(after), len(before))
        self.assertEqual(set(after), set(before))
        for key, bags in after.items():
            planting_id = key[1]
            expected = wanted.get(planting_id, before[key])
            self.assertEqual(bags, expected, key)
        self.assertEqual({item["planting_id"] for item in answer["set"]}, set(wanted))

    def test_the_database_stays_whole(self):
        self.add_all([{"planting_id": planting_id, "bags": 2} for planting_id in self.offered])

        self.assertEqual(self.sqlite_checks(), ("ok", [], []))

    def test_a_planting_named_twice_gets_its_last_value(self):
        target = self.offered[0]

        self.add_all([{"planting_id": target, "bags": 1}, {"planting_id": target, "bags": 3}])

        self.assertEqual({bags for key, bags in self.plantings_table().items() if key[1] == target}, {3.0})

    def test_a_bad_value_writes_nothing(self):
        before = self.plantings_table()

        with self.assertRaises(GardenError):
            self.add_all([{"planting_id": self.offered[0], "bags": 2}, {"planting_id": self.offered[1], "bags": -1}])

        self.assertEqual(self.plantings_table(), before)

    def test_a_planting_not_in_the_plan_writes_nothing(self):
        before = self.plantings_table()

        with self.assertRaises(GardenError):
            self.add_all([{"planting_id": self.offered[0], "bags": 2}, {"planting_id": "no-such|LSF27|0|direct",
                                                                         "bags": 1}])

        self.assertEqual(self.plantings_table(), before)

    def test_a_backup_is_kept_before_the_change(self):
        backups = os.path.join(self.data_folder, "local", "backup")
        before = set(os.listdir(backups)) if os.path.isdir(backups) else set()

        self.add_all([{"planting_id": self.offered[0], "bags": 2}])

        after = set(os.listdir(backups))
        self.assertTrue(any("before-bags" in name for name in after - before), after - before)

    def test_the_page_puts_an_empty_box_and_the_best_bag_size_before_each_planting(self):
        page = webview.weeks_page(self.data_folder)

        self.assertIn("<li class='gap-candidate'><label><input class='gap-bags' type='number'", page)
        self.assertIn("step='1' inputmode='numeric' value='' data-planting-id=", page)
        self.assertRegex(page, r"<span class='gap-bag-size'>\d+(\.\d+)?g bags</span></label> ")
        self.assertNotIn("placeholder='bags'", page)
        self.assertNotIn("Add bags</button>", page)
        self.assertIn("id='add-all-gap-bags'", page)

    def test_the_running_total_waits_hidden_under_the_headline(self):
        page = webview.weeks_page(self.data_folder)

        self.assertIn("<span class='gap-standing' hidden></span></summary>", page)
        self.assertIn(".gap-standing { display: block; text-align: center;", webview.STYLE)

    def test_the_running_total_breaks_at_its_comma_only_when_too_wide(self):
        start = webview.SCRIPT.index("function gapRunStanding(run) {")
        standing = webview.SCRIPT[start:webview.SCRIPT.index("\n}\n", start)]

        self.assertIn('standing.replaceChildren(standingPhrase(addedWords), " ", standingPhrase(thresholdWords));', standing)
        self.assertIn('" lb,";', standing)
        self.assertIn(".gap-standing-phrase { display: inline-block; }", webview.STYLE)

    def test_the_footnotes_are_numbered_superscripts_in_the_order_the_page_uses_them(self):
        page = webview.weeks_page(self.data_folder)

        self.assertIn("Your hunger threshold<sup class='footnote-mark'><a href='#footnote-1'>1</a></sup> is currently not set, so it has defaulted to", page)
        self.assertIn(": nothing<sup class='footnote-mark'><a href='#footnote-3'>3</a></sup> to harvest.", page)
        self.assertNotIn("nothing* to harvest", page)
        self.assertNotIn("available**", page)
        notes = [page.index("id='footnote-%d'><sup>%d</sup> " % (number, number)) for number in (1, 2, 3, 4, 5)]
        self.assertEqual(notes, sorted(notes))
        self.assertIn("<b>Hunger threshold</b> is a configuration value you may set using the form above.", page)
        self.assertIn("<strong>Nothing to harvest</strong> means no planting in your plan, annual or perennial, is "
                      "projected to produce anything ready for harvest during the weeks of that <em>hunger window</em>"
                      "<sup class='footnote-mark'><a href='#footnote-4'>4</a></sup>. You're left to rely on your pantry "
                      "or the grocery store.", page)
        self.assertIn("But you are none too early to plan now, so your garden feeds your family during this window "
                      "next year.", page)
        self.assertIn("<b>Hunger window</b>: the weeks when the garden's projected harvest falls below the configured "
                      "or default hunger threshold<sup class='footnote-mark'><a href='#footnote-1'>1</a></sup>", page)
        self.assertIn("<b>Available</b> means", page)

    def test_no_link_sits_inside_another_on_the_page(self):
        page = webview.weeks_page(self.data_folder)

        for opening in re.finditer(r"<a ", page):
            closing = page.index("</a>", opening.end())
            self.assertNotIn("<a ", page[opening.end():closing])

    def test_the_running_total_glows_each_time_a_bag_count_changes_it(self):
        start = webview.SCRIPT.index("function gapRunStanding(run) {")
        standing = webview.SCRIPT[start:webview.SCRIPT.index("\n}\n", start)]

        self.assertIn("drawAttentionTo(standing);", standing)
        self.assertIn('element.classList.add("just-changed");', webview.SCRIPT)
        self.assertIn(".gap-standing.just-changed { animation: just-changed", webview.STYLE)
        self.assertIn("@media (prefers-reduced-motion: reduce)", webview.STYLE)

    def test_the_threshold_paragraph_says_how_it_was_set_and_what_people_eat(self):
        defaulted = webview.hunger_threshold_words(
            {"source": "formula", "need_lb_per_week": None, "lean_line_lb": 1.85, "average_week_lb": 3.7})
        configured = webview.hunger_threshold_words(
            {"source": "setting", "need_lb_per_week": 6.0, "lean_line_lb": 6.0, "average_week_lb": 3.7})

        self.assertIn("is currently not set, so it has defaulted to <span class='estimate'>1.9 lb</span> a week.", defaulted)
        self.assertIn("If it takes more than <span class='estimate'>1.9 lb</span> each week", defaulted)
        self.assertIn("has been set in your garden's configuration at 6 lb of produce each week.", configured)
        self.assertIn("If it takes more or less than 6 lb each week", configured)
        for words in (defaulted, configured):
            self.assertIn("The Dietary Guidelines for Americans%s recommend" % webview.footnote_mark(webview.RESEARCH), words)
            self.assertIn("roughly 4 to 6 pounds of vegetables per person each week", words)

    def test_the_form_holds_the_configured_value_or_nothing(self):
        defaulted = webview.hunger_line({"source": "formula", "need_lb_per_week": None, "lean_line_lb": 1.85,
                                         "average_week_lb": 3.7})
        configured = webview.hunger_line({"source": "setting", "need_lb_per_week": 6.0, "lean_line_lb": 6.0,
                                          "average_week_lb": 3.7})

        self.assertIn("id='hunger-threshold' type='number' min='0' step='0.5' value=''", defaulted)
        self.assertIn("id='hunger-threshold' type='number' min='0' step='0.5' value='6'", configured)

    def test_the_script_marks_available_with_its_own_footnote_number(self):
        self.assertIn(webview.footnote_mark(webview.AVAILABLE), webview.SCRIPT)

    def test_footnote_two_cites_the_guidelines_and_the_yield_guide(self):
        page = webview.weeks_page(self.data_folder)

        for link in ("https://www.dietaryguidelines.gov/sites/default/files/2020-12/Dietary_Guidelines_for_Americans_2020-2025.pdf",
                     "https://www.realfood.gov/documents/DGA.pdf",
                     "https://homesteadcalc.com/blog/garden-yield-guide"):
            self.assertIn("href='%s'" % link, page)

    def test_opening_one_window_closes_the_one_open_before(self):
        self.assertIn('document.querySelectorAll("details.gap-run[open]")', webview.SCRIPT)
        self.assertIn("if (other !== opened) other.open = false;", webview.SCRIPT)

    def test_find_a_crop_here_clears_the_search_and_redraws_the_windows(self):
        start = webview.SCRIPT.index("function afterAddingOnHarvestByWeek(said) {")
        after = webview.SCRIPT[start:webview.SCRIPT.index("\n}\n", start)]

        self.assertIn('document.getElementById("find").value = "";', after)
        self.assertIn('document.getElementById("find-results").textContent = "";', after)
        self.assertIn('window.location.hash = "add-a-crop";', after)
        self.assertIn("window.location.reload();", after)
        self.assertIn("if (unsaved.length) {", after)
        self.assertIn("Press Add these Plantings to the Plan above to keep the", after)

    def test_a_variety_with_no_bag_size_just_says_bags(self):
        self.assertEqual(webview.bag_size_words(None), "bags")
        self.assertEqual(webview.bag_size_words(10.0), "10g bags")


if __name__ == "__main__":
    unittest.main()


class ViewAllAndAddACropTest(unittest.TestCase):
    """Every planting for a hungry run past the first four; a crop added with a bag shows on the page (#354; @hesco,
    in chat, 2026-12-23 05:15, 05:24)."""

    def setUp(self):
        home = tempfile.mkdtemp()
        self.environment = mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home})
        self.environment.start()
        self.data_folder = os.path.join(home, "garden", "data")
        os.makedirs(self.data_folder)
        command = [sys.executable, "-m", "garden", "--data-dir", self.data_folder, "data", "import-ods", ODS, "-y", "-q"]
        subprocess.run(command, cwd=ROOT, check=True, capture_output=True, env=dict(os.environ))

    def tearDown(self):
        self.environment.stop()

    def test_view_all_gives_every_planting_of_a_run_past_the_first_four(self):
        runs = plan_by_week.gaps_view(self.data_folder, include_growing=True)["runs"]
        widest = max(range(len(runs)), key=lambda index: len(runs[index].candidates))

        answer = api.get_run_candidates(self.data_folder, {"path": {"index": str(widest)}}, {})

        self.assertGreater(len(answer["candidates"]), webview.GAP_CANDIDATES_SHOWN)
        self.assertEqual(len(answer["candidates"]), len(runs[widest].candidates))

    def test_each_run_has_its_centered_view_all_link_and_the_page_ends_with_add_a_crop(self):
        page = webview.weeks_page(self.data_folder)
        runs_with_more = sum(1 for run in plan_by_week.gaps_view(self.data_folder, include_growing=True)["runs"]
                             if len(run.candidates) > webview.GAP_CANDIDATES_SHOWN)

        self.assertEqual(page.count("additional available<sup class='footnote-mark'>5</sup> varieties harvest-able in this window</a>"), runs_with_more)
        self.assertIn("class='harvest_by_the_week--add_a_crop'", page)
        self.assertIn("Even adding a single bag to the plan will make a variety visible here.", page)
        self.assertIn("Because of space limitations we have collapsed the view. Click on one of the hunger windows.", page)
        self.assertIn("use the <b>Add these Plantings to the Plan</b> button to update your plan, which reloads this "
                      "page, permitting you to continue to plan what might feed your family three, six or more months "
                      "from now.</p>", page)
        self.assertIn(">Add these Plantings to the Plan</button>", page)
        self.assertNotIn("Add all these bags", page)
        self.assertNotIn("View … additional available varieties</em> links", page)
        self.assertIn("id='refresh-weeks'", page)
        self.assertGreater(page.index("harvest_by_the_week--add_a_crop"), page.index("Hungry weeks &mdash; filling the gap</h2>"))

    def test_adding_a_crop_with_a_bag_puts_it_on_the_page_and_keeps_the_database_whole(self):
        from garden import plant_bags
        variety = "Kale 'Dwarf Siberian'"
        connection = db.connect(self.data_folder, readonly=True)
        try:
            offered = plant_bags.variety_plantings(connection, os.path.join(ROOT, "data", "crops",
                                                                            "crop_reference.json"), variety)
        finally:
            connection.close()
        planting_id = next(planting["planting_id"] for planting in offered["plantings"] if not planting["in_plan"])
        rows_before = sqlite3.connect(db.db_path(self.data_folder)).execute("SELECT COUNT(*) FROM plantings").fetchone()[0]

        done = api.set_planting_bags(self.data_folder, {"path": {"planting_id": planting_id}},
                                     {"bags": 1, "variety": variety})

        connection = sqlite3.connect(db.db_path(self.data_folder))
        try:
            added = connection.execute("SELECT bags_to_plant FROM plantings WHERE planting_id = ?",
                                       (planting_id,)).fetchall()
            rows_after = connection.execute("SELECT COUNT(*) FROM plantings").fetchone()[0]
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            doubled = connection.execute("SELECT COUNT(*) FROM (SELECT 1 FROM plantings GROUP BY species_variety, "
                                         "planting_id, row_type, planting_number HAVING COUNT(*) > 1)").fetchone()[0]
        finally:
            connection.close()
        self.assertTrue(done["added"])
        self.assertEqual({row[0] for row in added}, {1.0})
        self.assertEqual(rows_after, rows_before + len(added))
        self.assertEqual((integrity, doubled), ("ok", 0))
        self.assertIn(variety, str(plan_by_week.plan_view(self.data_folder)["plantings"]))

    def test_0_bags_on_a_planting_not_in_the_plan_still_adds_nothing(self):
        done = api.set_planting_bags(self.data_folder, {"path": {"planting_id": "nothing|LSF27|0|direct"}},
                                     {"bags": 0, "variety": "Kale 'Dwarf Siberian'"})

        self.assertFalse(done["added"])
        self.assertEqual(done["rows"], [])

    def test_the_chart_draws_the_lean_line_with_its_legend_entry(self):
        svg = plan_by_week.harvest_chart_svg(self.data_folder)

        self.assertIn("lean line:", svg)
        self.assertIn("#c0392b", svg)


class AccordionAndRunningTotalTest(unittest.TestCase):
    """Each hungry window collapsed, opening to its crops; the link counts the rest; a footnote says what available
    means; the boxes carry what a bag adds a week, for the running total (#354; @hesco, in chat, 2026-12-23 06:07)."""

    @classmethod
    def setUpClass(cls):
        home = tempfile.mkdtemp()
        cls.environment = mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home})
        cls.environment.start()
        cls.data_folder = os.path.join(home, "garden", "data")
        os.makedirs(cls.data_folder)
        command = [sys.executable, "-m", "garden", "--data-dir", cls.data_folder, "data", "import-ods", ODS, "-y", "-q"]
        subprocess.run(command, cwd=ROOT, check=True, capture_output=True, env=dict(os.environ))
        cls.runs = plan_by_week.gaps_view(cls.data_folder, include_growing=True)["runs"]
        cls.page = webview.weeks_page(cls.data_folder)

    @classmethod
    def tearDownClass(cls):
        cls.environment.stop()

    def test_each_window_is_collapsed_with_a_link_to_open_and_one_to_close(self):
        self.assertEqual(self.page.count("<details class='gap-run'"), len(self.runs))
        self.assertNotIn("<details class='gap-run' open", self.page)
        self.assertNotIn("Show the crops harvest-able then", self.page)
        self.assertEqual(self.page.count("<details class='gap-run' name='gap-runs'"), len(self.runs))
        self.assertEqual(self.page.count(">Collapse this window</a>"), len(self.runs))

    def test_the_link_counts_the_additional_available_plantings(self):
        widest = max(self.runs, key=lambda run: len(run.candidates))
        additional = len(widest.candidates) - webview.GAP_CANDIDATES_SHOWN

        self.assertIn(webview.view_all_text(additional) + "</a>", self.page)
        self.assertIn("View %d additional available<sup class='footnote-mark'>5</sup> varieties harvest-able in this window</a>" % additional, self.page)

    def test_a_footnote_says_what_available_means_and_how_to_add_more(self):
        self.assertIn("<b>Available</b> means a planting in your plan whose harvest would fall in that window", self.page)
        self.assertGreater(self.page.index("gap-footnote"), self.page.index("harvest_by_the_week--add_a_crop"))

    def test_each_box_knows_what_a_bag_adds_a_week_and_each_window_its_weekly_shortfall(self):
        import re

        lean = next(index for index, run in enumerate(self.runs) if run.kind == "lean")
        window = re.search(r"<details class='gap-run' name='gap-runs' id='gap-run-%d' data-weeks='(\d+)' data-shortfall-lb='([\d.]+)'>"
                           % lean, self.page)
        self.assertEqual(int(window.group(1)), self.runs[lean].weeks)
        self.assertAlmostEqual(float(window.group(2)), self.runs[lean].pounds_short, places=1)
        self.assertIn("data-lb-per-bag-week='", self.page)
        self.assertIn("oninput='gapStanding(this)'", self.page)

    def test_add_all_reads_every_box_on_the_page_open_or_collapsed(self):
        script = webview.SCRIPT
        start = script.index("async function addAllGapBags(button) {")
        add_all = script[start:script.index("\n}\n", start)]

        self.assertIn('document.querySelectorAll(".gap-bags")', add_all)
        self.assertNotIn("[open]", add_all)
        self.assertIn("return item.bags !== null && item.bags >= 0 && item.bags !== item.in_plan;", add_all)



class GrowingPlantingsOfferedTest(unittest.TestCase):
    """Plantings already in the plan are offered too while their date is ahead, their box showing their bags; the
    heading gives the shortfall per week (#354; @hesco, in chat, 2026-12-23 06:43)."""

    @classmethod
    def setUpClass(cls):
        home = tempfile.mkdtemp()
        cls.environment = mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home})
        cls.environment.start()
        cls.data_folder = os.path.join(home, "garden", "data")
        os.makedirs(cls.data_folder)
        command = [sys.executable, "-m", "garden", "--data-dir", cls.data_folder, "data", "import-ods", ODS, "-y", "-q"]
        subprocess.run(command, cwd=ROOT, check=True, capture_output=True, env=dict(os.environ))
        cls.window_runs = plan_by_week.gaps_view(cls.data_folder, include_growing=True)["runs"]
        cls.command_line_runs = plan_by_week.gaps_view(cls.data_folder)["runs"]

    @classmethod
    def tearDownClass(cls):
        cls.environment.stop()

    def growing(self):
        return [candidate for run in self.window_runs for candidate in run.candidates if candidate.bags_in_plan]

    def test_growing_plantings_whose_date_is_ahead_are_offered_in_the_window(self):
        self.assertTrue(self.growing())
        self.assertTrue(all(not candidate.too_late for candidate in self.growing()))

    def test_the_command_line_and_report_still_offer_only_switched_off_plantings(self):
        offered = [candidate for run in self.command_line_runs for candidate in run.candidates]

        self.assertTrue(offered)
        self.assertTrue(all(candidate.bags_in_plan == 0 for candidate in offered))

    def test_a_growing_plantings_box_shows_its_bags_and_a_switched_off_ones_is_empty(self):
        growing = self.growing()[0]

        line = webview.candidate_line(growing, 4)

        self.assertIn("value='%g'" % growing.bags_in_plan, line)
        self.assertIn("data-bags-in-plan='%g'" % growing.bags_in_plan, line)
        self.assertIn("(in your plan: %g bag(s))" % growing.bags_in_plan, line)
        switched_off = next(candidate for run in self.window_runs for candidate in run.candidates
                            if not candidate.bags_in_plan and not candidate.too_late)
        self.assertIn("value='' data-planting-id=", webview.candidate_line(switched_off, 4))

    def test_the_lean_heading_gives_the_shortfall_per_week(self):
        lean = next(run for run in self.window_runs if run.kind == "lean")
        page = webview.weeks_page(self.data_folder)

        self.assertIn("less than usual (%.1f lb short, %.1f lb per week)"
                      % (lean.pounds_short, lean.pounds_short / lean.weeks), page)

    def test_the_running_total_counts_only_the_change_from_the_plan(self):
        script = webview.SCRIPT
        start = script.index("function gapRunStanding(run) {")
        standing = script[start:script.index("\n}\n", start)]

        self.assertIn('const bags = box.value === "" ? inPlan : Number(box.value);', standing)
        self.assertIn("added += (bags - inPlan) *", standing)
