"""#56: the report made from the database and the Python model, without LibreOffice.

Content (garden/report/content.py) is checked against garden.model and the database, with no browser. The printed
PDF is checked when Playwright's Chromium is installed: sections in order, the contents' page numbers, and the key
numbers of the plan on their pages.
"""
import datetime
import importlib.util
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import model                                    # noqa: E402
from garden.report import content, render                   # noqa: E402
from test_data import run, ODS                              # noqa: E402

TEMPLATE = os.path.join(ROOT, "data", "templates", "workbook.ods")
FIXED_TIME = datetime.datetime(2026, 12, 7, 9, 30, tzinfo=datetime.timezone.utc)


def have_chromium():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as playwright:
            playwright.chromium.launch().close()
        return True
    except Exception:
        return False


class ReportContentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp(prefix="garden-report-")
        cls.data = os.path.join(cls.folder, "data")
        code, _, error = run("--data-dir", cls.data, "data", "import-ods", ODS, "-y", "-q")
        assert code == 0, error
        cls.connection = sqlite3.connect(os.path.join(cls.data, "local", "garden.sqlite"))
        cls.results = model.calculate(cls.connection)
        cls.report = content.report_content(cls.connection, cls.data, template_workbook=TEMPLATE, now=FIXED_TIME)

    @classmethod
    def tearDownClass(cls):
        cls.connection.close()
        shutil.rmtree(cls.folder)

    def fact(self, facts, label):
        return next(fact.value for fact in facts if fact.label == label)

    def test_the_vendors_photo_comes_first_on_its_variety_page(self):
        """#27: the photo of the variety as sold, credited to the vendor, ahead of other photos."""
        variety = self.report.varieties[0].variety
        vendor_photos = {variety: [{"file": "seed_ingest/images/x/1.jpg", "vendor": "Test Seed Co",
                                    "credit": "© Test Seed Co"}]}
        report = content.report_content(self.connection, self.data, vendor_photos=vendor_photos,
                                        template_workbook=TEMPLATE, now=FIXED_TIME)
        page = next(page for page in report.varieties if page.variety == variety)
        self.assertEqual(page.photos[0]["caption"], "As sold (Test Seed Co)")
        self.assertEqual(page.photos[0]["credit"], "As sold: © Test Seed Co")
        other = next(page for page in report.varieties if page.variety != variety)
        self.assertFalse(any(photo["caption"].startswith("As sold") for photo in other.photos))

    def test_title_comes_from_the_frost_dates(self):
        self.assertEqual(self.report.year, 2027)
        self.assertEqual(self.report.title, "2027 Grow-Bag Garden Plan")

    def test_cover_facts(self):
        facts = self.report.cover.facts
        self.assertEqual(self.fact(facts, "Varieties with plantings enabled"), "35")
        self.assertEqual(self.fact(facts, "Plantings enabled"), "60 of 195 in the plan (the rest are recommendations)")
        self.assertEqual(self.fact(facts, "Bag-plantings enabled (bags x plantings)"), "89")
        self.assertEqual(self.fact(facts, "Anticipated harvest, enabled plantings"), "255 lb")
        self.assertEqual(self.fact(facts, "Projected harvest value: wholesale / retail / farmers market"),
                         "$287 / $170 / $893")
        self.assertEqual(self.fact(facts, "Share of harvest (lb) with a market price"), "89% / 71% / 89%")
        self.assertTrue(self.report.cover.warnings, "the fixture has MISMATCHed indoor-start pairs")

    def test_budget_tables_are_the_model(self):
        budget = self.report.budget
        self.assertEqual(budget.bag_table.rows, self.results.budget["bag_sizes"])
        self.assertEqual(budget.week_table.rows, self.results.budget["weeks"])
        self.assertEqual(budget.bag_table.totals["total_cost"], self.results.budget["bag_totals"]["total_cost"])
        first_value_row = budget.value_table.rows[0]
        self.assertEqual(first_value_row["retail"],
                         self.results.budget["value"]["retail"]["value_of_enabled_plantings"])
        # bags in use and projected harvest are one chart, on the cover (#274)
        self.assertEqual([chart.title for chart in budget.charts], ["Food crops in harvest by week"])
        cover_chart = self.report.cover.harvest_chart
        self.assertEqual(cover_chart.bags, [week["bags_in_use_total"] for week in self.results.budget["weeks"]])

    def test_weekly_is_the_model(self):
        # weeks with nothing to plant are left out (#277, @hesco, 2026-12-16)
        self.assertEqual(self.report.weekly.week_table.rows,
                         [week for week in self.results.weekly if week["total_actions"]])
        self.assertEqual(self.report.weekly.week_table.totals["total_actions"], 70)

    def test_plantings_lists_every_row(self):
        table = self.report.plantings.table
        self.assertEqual(len(table.rows), len(self.results.plantings))
        self.assertIn("7 indoor-start pair(s) out of sync", self.report.plantings.attention)
        self.assertEqual(table.row_classes.count("warning"), 14)

    def test_settings_groups(self):
        headings = [block.heading for block in self.report.settings]
        self.assertIn("Frost and anchor dates", headings)
        frost = next(block for block in self.report.settings if block.heading == "Frost and anchor dates")
        self.assertEqual([row["label"] for row in frost.table.rows], ["NOW26", "LSF27", "FFF27", "LSF28"])
        bags = next(block for block in self.report.settings if block.table.columns[0].label == "bag_size_gal")
        five_gallon = next(row for row in bags.table.rows if row["label"] == 5)
        self.assertEqual(five_gallon["meaning"], "0.67 cu ft of soil (nominal)")

    def test_shopping_list_matches_the_budget(self):
        """The report's Shopping list is `garden shop`'s list; with no bags counted it buys what the Budget does."""
        shop = self.report.shopping
        self.assertFalse(shop.owned_counted)
        bags_cost = sum(line.cost or 0 for line in shop.bags)
        self.assertAlmostEqual(bags_cost + shop.soil_new_cost, 1130.62, places=2)
        self.assertTrue(all(line.owned == 0 for line in shop.bags))
        self.assertTrue(any(line.estimate_from for line in shop.seeds), "#82: TBD rows priced as estimates")

    def test_workbook_texts(self):
        read_me_headings = [block.heading for block in self.report.read_me]
        self.assertIn("HOW PLAN DATES WORK", read_me_headings)
        column_rows = sum(len(block.table.rows) for block in self.report.columns if block.table)
        self.assertGreater(column_rows, 50)

    def test_variety_pages(self):
        pages = self.report.varieties
        self.assertEqual(len(pages), 35)
        self.assertEqual([page.variety for page in pages], sorted(page.variety for page in pages))
        strawberry = pages[0]
        self.assertEqual(strawberry.variety, "Alpine strawberry 'Regina'")
        self.assertEqual(strawberry.harvest_totals["enabled_lb"], 3.2)
        self.assertTrue(strawberry.summary.startswith("2 bagged planting(s) enabled (2 bag-plantings, est. 3.2 lb)"))
        for page in pages:
            enabled_pounds = sum(row["est_total_yield_lb"] or 0 for row, css in zip(page.plantings.rows,
                                                                                   page.plantings.row_classes)
                                 if css == "enabled" and row["row_type"] != content.START_INDOORS
                                 and row["first_harvest_date"])
            self.assertAlmostEqual(page.harvest_totals["enabled_lb"], round(enabled_pounds, 1), places=1, msg=page.variety)

    def test_formats(self):
        self.assertEqual(render.format_value(-237.3025, "usd"), "-$237.30")
        self.assertEqual(render.format_value(45.5, "usd0"), "$46")
        self.assertEqual(render.format_value(0.8872, "percent"), "89%")
        self.assertEqual(render.format_value(datetime.date(2027, 3, 20), "date"), "2027-03-20")
        self.assertEqual(render.format_value(None, "lb"), "")
        self.assertEqual(render.format_value(2.0, "count"), "2")


@unittest.skipUnless(have_chromium(), "needs Playwright with Chromium")
class ReportPdfTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp(prefix="garden-report-pdf-")
        cls.data = os.path.join(cls.folder, "data")
        code, _, error = run("--data-dir", cls.data, "data", "import-ods", ODS, "-y", "-q")
        assert code == 0, error
        from garden import report
        cls.result = report.build(cls.data, os.path.join(cls.folder, "out"), template_workbook=TEMPLATE)
        from pypdf import PdfReader
        cls.pages = [page.extract_text() or "" for page in PdfReader(cls.result["pdf"]).pages]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder)

    def test_sections_in_order(self):
        titles = [title for title, _, _ in self.result["sections"]]
        self.assertEqual(titles, ["Cover", "Budget and charts", "Shopping list", "Settings", "Appendix A: Variety summaries",
                                  "Appendix B: Read me", "Appendix C: Column guide", "Appendix D: Plantings",
                                  "Appendix E: Weekly summary"])
        self.assertEqual(len(self.pages), self.result["pages"])

    def test_contents_page_numbers_point_at_their_sections(self):
        contents = self.pages[1]
        for title, first_page, _ in self.result["sections"][1:]:
            self.assertIn(title, contents)
            footer = self.pages[first_page - 1][-120:]
            self.assertIn("Page %d of %d" % (first_page, len(self.pages)), footer)

    def test_key_numbers_on_their_pages(self):
        budget_first = self.result["sections"][1][1]
        budget_text = self.pages[budget_first - 1]
        self.assertIn("$1,130.62", budget_text.replace("\n", " "))           # bag + soil cost
        weekly_first = self.result["sections"][-1][1]
        weekly_text = " ".join(self.pages[weekly_first - 1:])
        self.assertIn("2026-11-23", weekly_text)
        self.assertNotIn("", " ".join(self.pages), "text extracts cleanly (no private-use glyphs)")


class LegacyRemovedTest(unittest.TestCase):
    """#56 phase 6: the LibreOffice pipeline is gone after 0.29.0; asking for it says so and what to use instead."""

    def test_legacy_options_explain_the_removal(self):
        folder = tempfile.mkdtemp()
        try:
            for option in (["--legacy"], ["--sheet", ODS]):
                code, printed, errors = run("--data-dir", os.path.join(folder, "data"), "report", "build", *option)
                self.assertNotEqual(code, 0, option)
                self.assertIn("was removed after 0.29.0", errors)
                self.assertIn("garden report build", errors)
        finally:
            shutil.rmtree(folder)


@unittest.skipUnless(importlib.util.find_spec("playwright"), "Playwright isn't installed for this Python")
class MissingChromiumTest(unittest.TestCase):
    """Playwright installed but its Chromium missing: a clear message, not a traceback (.claude/CLAUDE.md: optional at run time)."""

    def test_says_how_to_install_it(self):
        from garden.db import GardenError
        from garden.report import render
        # with no Chromium of the computer's own to fall back on either (#474)
        with tempfile.TemporaryDirectory() as empty, mock.patch.dict(os.environ, {"PLAYWRIGHT_BROWSERS_PATH": empty}), \
                mock.patch.object(render, "system_chromium", return_value=None):
            with self.assertRaises(GardenError) as raised:
                with render.Printer(empty):
                    pass
        self.assertIn("playwright install chromium", str(raised.exception))
        self.assertIn(empty, str(raised.exception))


if __name__ == "__main__":
    unittest.main()
