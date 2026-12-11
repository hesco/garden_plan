"""#32: the workbook's texts that describe the plan follow the plan year, zone and place."""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import db, plantexts                           # noqa: E402
from test_data import run                                  # noqa: E402

try:
    import uno  # noqa: F401
    HAVE_LO = bool(shutil.which("soffice"))
except ImportError:
    HAVE_LO = False


class PlanTextsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="garden-texts-"))
        home = os.path.join(self.tmp, "home")
        patcher = mock.patch.dict(os.environ, {"HOME": home, "XDG_CONFIG_HOME": os.path.join(home, ".config")})
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("GARDEN_HOME", None)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def garden(self, *answers):
        workspace = os.path.join(self.tmp, "garden")
        code, out, err = run("init", workspace, "--non-interactive", "--no-default", "--no-link", *answers)
        self.assertEqual(code, 0, out + err)
        return os.path.join(workspace, "data")

    def texts(self, data):
        connection = db.connect(data, readonly=True)
        try:
            return {(sheet, cell): text for sheet, cell, _, text in plantexts.filled_texts(connection, data)}
        finally:
            connection.close()

    def test_a_2027_garden_keeps_the_template_texts(self):
        data = self.garden("--year", "2027", "--start-date", "2026-11-28", "--zone", "8b",     # the template's site
                           "--last-spring-frost", "03-20", "--first-fall-frost", "11-15")
        for sheet, cell, template_text, text in self.filled(data):
            self.assertEqual(text, template_text, (sheet, cell))

    def filled(self, data):
        connection = db.connect(data, readonly=True)
        try:
            return plantexts.filled_texts(connection, data)
        finally:
            connection.close()

    def test_a_2028_garden_says_2028(self):
        data = self.garden("--year", "2028", "--zone", "7a", "--postal", "99999")
        texts = self.texts(data)
        self.assertEqual(texts[("Read me", "A1")], "2028 Grow-Bag Garden Plan (zone 7a, small sunny pad)")
        self.assertIn("plan horizon (2029-05-31)", texts[("Read me", "A21")])
        self.assertIn("postal code 99999", texts[("Columns", "A61")])
        for (sheet, cell), text in texts.items():
            self.assertNotIn("2027", text.replace("2027-", "x"), (sheet, cell))    # a 2027 date may start the plan
            self.assertNotIn(plantexts.DEFAULT_PLACE, text, (sheet, cell))

    @unittest.skipUnless(HAVE_LO, "needs LibreOffice and python3-uno")
    def test_the_new_report_says_2028(self):
        """#73: the report's Appendices B and C (Read me, Columns) carry the plan's texts, not the template's."""
        from garden.report import content
        data = self.garden("--year", "2028", "--postal", "99999")
        connection = db.connect(data, readonly=True)
        try:
            report = content.report_content(connection, data)
        finally:
            connection.close()

        appendix_text = repr(report.read_me) + repr(report.columns)
        self.assertIn("2028 Grow-Bag Garden Plan", appendix_text)
        self.assertNotIn("2027 Grow-Bag", appendix_text)
        self.assertNotIn(plantexts.DEFAULT_PLACE, appendix_text)

    def test_sheet_build_writes_them(self):
        from garden import odsread
        data = self.garden("--year", "2028")
        code, out, err = run("--data-dir", data, "sheet", "build", "-q")
        self.assertEqual(code, 0, out + err)
        built = os.path.join(data, "local", "out", "garden_plan_2028.ods")
        sheets = odsread.read_ods(built, sheets=["Read me", "Budget"])
        self.assertEqual(sheets["Read me"][0][0][0], "2028 Grow-Bag Garden Plan (zone 6b, small sunny pad)")   # the example site
        budget_note = sheets["Budget"][18][2][0]
        self.assertIn("late harvests (after 2029-", budget_note)


if __name__ == "__main__":
    unittest.main()
