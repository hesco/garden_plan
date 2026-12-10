"""#54: the plan's calculations in Python (garden.model) give the values LibreOffice calculated in the 2027 workbook.

The fixture holds LibreOffice's last calculated value of every formula cell. Every calculated value is compared with
it: 239 plantings x 50 columns, Market Prices, Seed costs, Varieties, Seed vendors, Weekly (80 weeks), Budget (bag
sizes, 79 weeks, summary) and Settings.

Two known differences, both the workbook's, not the Python's:
  - Plantings row 22: the fixture's cached values are stale; LibreOffice gives the Python value once it recalculates
    (checked by test_stale_row_matches_a_recalculation when LibreOffice is installed).
  - Seed costs row 35 (Giant Winter Spinach): the workbook has no latest_for_vendor formula on that row.
Stdlib only; no LibreOffice needed except for the one recalculation test.
"""
import datetime
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import model                                    # noqa: E402
from garden.model import cache                              # noqa: E402
from model_expected import read_expected                    # noqa: E402
from test_data import run, ODS                              # noqa: E402

SPREADSHEET_DAY_ZERO = datetime.date(1899, 12, 30)          # date serial numbers count days from here

# Plantings row 22 (Arugula, direct sow) has a winter delay of exactly 31.5 days on paper (45 stall days x 0.7), which
# is 31.499999999999996 in floating point. The saved workbook and LibreOffice 25.2 round it to 32, as garden does;
# LibreOffice 24.2 rounds the binary value to 31. Its dates follow from that one day.
HALF_DAY_PLANTING_ROW = 22
HALF_DAY_COLUMNS = {"winter_growth_delay_days", "first_harvest_date", "harvest_window_end", "bag_weeks_occupied",
                    "calc_first_serial", "calc_end_serial"}
SEED_COST_WITHOUT_FORMULA = 35 - 5                          # Seed costs sheet row 35, as an index into the table

BUDGET_SUMMARY_CELLS = {                                    # Budget cell: (results section, item)
    "B13": ("bag_totals", "peak_bags_in_use"), "D13": ("bag_totals", "bag_cost"),
    "E13": ("bag_totals", "soil_cu_ft"), "F13": ("bag_totals", "soil_cost"), "G13": ("bag_totals", "total_cost"),
    "B14": ("summary", "indoor_start_pairs_out_of_sync"), "B15": ("summary", "annual_soil_topup_cost"),
    "B16": ("summary", "weeks_with_no_food_harvest"), "B17": ("summary", "weeks_in_plan"),
    "B18": ("summary", "projected_harvest_lb"),
}
HARVEST_VALUE_CELLS = {                                     # Budget row: harvest value item, for columns B, C, D
    21: "value_of_enabled_plantings", 23: "revenue_per_soil_gallon", 24: "bag_and_soil_cost",
    25: "value_minus_cost", 26: "harvest_with_no_price_lb", 27: "share_of_harvest_with_a_price",
}
PRICE_KIND_BY_COLUMN = {"B": "wholesale", "C": "retail", "D": "farmers_market"}


def libreoffice_version():
    """(major, minor) of the installed LibreOffice ("LibreOffice 25.2.3.2 ..." -> (25, 2)), or None."""
    import re
    import subprocess
    try:
        text = subprocess.run(["soffice", "--version"], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.search(r"LibreOffice (\d+)\.(\d+)", text)
    return (int(found.group(1)), int(found.group(2))) if found else None


def same_value(calculated, expected):
    """True when a calculated value equals the spreadsheet's (blanks alike, numbers to 1 part in a million)."""
    if calculated in (None, "") and expected in (None, ""):
        return True
    if isinstance(calculated, datetime.date) and isinstance(expected, (int, float)):
        calculated = (calculated - SPREADSHEET_DAY_ZERO).days
    if isinstance(calculated, (int, float)) and isinstance(expected, (int, float)):
        return abs(calculated - expected) <= 1e-6 * max(1, abs(expected))
    return calculated == expected


class ModelAgainstWorkbookTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp(prefix="garden-model-")
        cls.data = os.path.join(cls.folder, "data")
        code, _, error = run("--data-dir", cls.data, "data", "import-ods", ODS, "-y", "-q")
        assert code == 0, error
        cls.connection = sqlite3.connect(os.path.join(cls.data, "local", "garden.sqlite"))
        cls.results = model.calculate(cls.connection)
        cls.expected = read_expected(ODS)

    @classmethod
    def tearDownClass(cls):
        cls.connection.close()
        shutil.rmtree(cls.folder)

    def assert_rows_match(self, calculated_rows, expected_rows, skip=lambda index, column: False):
        self.assertEqual(len(calculated_rows), len(expected_rows))
        differences = []
        for index, (calculated, expected) in enumerate(zip(calculated_rows, expected_rows)):
            for column, value in calculated.items():
                if column not in expected or skip(index, column):
                    continue
                if not same_value(value, expected[column]):
                    differences.append((index, column, value, expected[column]))
        self.assertEqual(differences[:10], [], "%d difference(s)" % len(differences))

    # ------------------------------------------------------------------------------------------ the sheets
    def test_plantings(self):
        self.assert_rows_match(self.results.plantings, self.expected.plantings)

        compared_columns = set(self.results.plantings[0]) & set(self.expected.plantings[0])
        self.assertGreaterEqual(len(compared_columns), 45, "most Plantings columns are compared")

    def test_market_prices(self):
        self.assert_rows_match(self.results.market_prices, self.expected.market_prices)
        ratio_cells = self.expected.price_ratio_cells
        for item, cell in (("average", "V5"), ("count", "V6"), ("median", "V7"), ("lowest", "V8"), ("highest", "V9")):
            self.assertTrue(same_value(self.results.price_ratios[item], ratio_cells[cell]), item)

    def test_seed_costs_vendors_varieties_settings(self):
        def no_formula(index, column):
            return index == SEED_COST_WITHOUT_FORMULA and column == "latest_for_vendor"
        self.assert_rows_match(self.results.seed_costs, self.expected.seed_costs, skip=no_formula)

        for vendor in self.expected.seed_vendors:
            self.assertEqual(self.results.vendor_counts[vendor["vendor"]], vendor["costs_recorded"])

        counts = [{"plantings": rows, "bags_enabled": bags} for rows, bags in self.results.variety_counts.values()]
        self.assert_rows_match(counts, self.expected.varieties)

        settings = self.expected.settings_cells
        for row in range(14, 21):
            gallons = settings["A%d" % row]
            self.assertTrue(same_value(self.results.soil_cu_ft_by_bag_size[gallons], settings["C%d" % row]))

    def test_weekly(self):
        self.assert_rows_match(self.results.weekly, self.expected.weekly)

    def test_budget(self):
        budget = self.results.budget
        self.assert_rows_match(budget["bag_sizes"], self.expected.budget_bag_sizes)
        self.assert_rows_match(budget["weeks"], self.expected.budget_weeks)

        cells = self.expected.budget_cells
        for cell, (section, item) in BUDGET_SUMMARY_CELLS.items():
            self.assertTrue(same_value(budget[section][item], cells[cell]), cell)
        for row, item in HARVEST_VALUE_CELLS.items():
            for column, kind in PRICE_KIND_BY_COLUMN.items():
                self.assertTrue(same_value(budget["value"][kind][item], cells["%s%d" % (column, row)]),
                                "%s%d" % (column, row))
        self.assertTrue(same_value(budget["value"]["farmers_market"]["placeholder_value"], cells["D22"]))

    # ---------------------------------------------------------------------------- a fresh LibreOffice recalculation
    @unittest.skipUnless(shutil.which("soffice"), "needs LibreOffice")
    def test_a_fresh_recalculation_agrees(self):
        """The model agrees with LibreOffice recalculating the workbook now, not only with the values saved in it.
        One row lands on an exact half (see HALF_DAY_PLANTING_ROW); LibreOffice before 25 rounds it the other way."""
        try:
            import uno  # noqa: F401  (soffice can be installed while this Python has no UNO bridge)
            from garden.uno_session import Office
        except ImportError:
            self.skipTest("needs python3-uno")
        recalculated = os.path.join(self.folder, "recalculated.ods")
        with Office() as office:
            document = office.load(ODS)
            document.calculateAll()
            office.save(document, recalculated)
            document.close(True)

        version = libreoffice_version()

        def rounds_halves_of_binary_noise_down(index, column):
            older = version is not None and version < (25,)
            return older and index + 5 == HALF_DAY_PLANTING_ROW and column in HALF_DAY_COLUMNS
        self.assert_rows_match(self.results.plantings, read_expected(recalculated).plantings,
                               skip=rounds_halves_of_binary_noise_down)

    def test_rounding_reads_through_binary_noise(self):
        from garden.model.numbers import round_half_away_from_zero
        self.assertEqual(round_half_away_from_zero(45 * (1 - 0.3)), 32)          # 31.499999999999996 on paper 31.5
        self.assertEqual(round_half_away_from_zero(2.5), 3)
        self.assertEqual(round_half_away_from_zero(-2.5), -3)
        self.assertEqual(round_half_away_from_zero(0.125, 2), 0.13)
        self.assertEqual(round_half_away_from_zero(2.675, 2), 2.68)
        self.assertEqual(round_half_away_from_zero(31.49, 0), 31)

    # ------------------------------------------------------------------------------------------------- cache
    def test_refresh_stores_results_once_until_inputs_change(self):
        connection = sqlite3.connect(os.path.join(self.data, "local", "garden.sqlite"))
        try:
            self.assertTrue(model.refresh(connection))
            self.assertFalse(model.refresh(connection), "inputs unchanged: nothing to do")

            stored = cache.read(connection, "plantings")
            self.assertEqual(len(stored), 239)
            self.assertEqual(stored[0]["in_bag_date"], self.results.plantings[0]["in_bag_date"].isoformat())

            with connection:
                connection.execute("UPDATE plantings SET bags_to_plant = 3 WHERE ord = (SELECT MIN(ord) FROM plantings)")
            self.assertTrue(model.refresh(connection), "an input changed: calculated again")
            self.assertEqual(cache.read(connection, "plantings")[0]["qty_to_plant"],
                             model.calculate(connection).plantings[0]["qty_to_plant"])

            written = cache.write_text(connection, self.data)
            self.assertIn(os.path.join(self.data, "local", "calculated", "weekly.csv"), written)
            self.assertEqual(cache.write_text(connection, self.data), [], "unchanged text is not rewritten")
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
