"""#13 phase 2: the workbook written without LibreOffice holds what LibreOffice's build holds.

The fixture garden is built with the odf writer (no LibreOffice) and every cell is compared with the values LibreOffice
saved in the fixture. The known differences are listed, each for a reason. With LibreOffice installed, the odf and uno
builds are also compared with each other.
"""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import db, odswrite, odsresults, sheet           # noqa: E402
from compare_ods import compare                             # noqa: E402
from test_data import run, ODS                              # noqa: E402

TEMPLATE = os.path.join(ROOT, "data", "templates", "workbook.ods")
LEFTOVER_PLANTING_ROWS = range(244, 248)          # formula rows below the fixture's table, with no data: removed


def known_difference(sheet_name, cell):
    """Differences from the fixture's saved values that are expected, each for a reason."""
    column = cell.rstrip("0123456789")
    row = int(cell[len(column):])
    if sheet_name == "Plantings" and row in LEFTOVER_PLANTING_ROWS:
        return True
    if sheet_name == "Columns" and cell == "C81":
        return True                       # every build rewrites the status help (sheet.STATUS_HELP)
    if sheet_name == "Local data" and column == "D":
        return True                       # the database records each value's source more fully than the fixture
    if sheet_name == "Seed costs" and column == "J" and row <= 16:
        return True                       # the fixture's rows 5-16 use 28.3495 g/oz, its prototype row 28.349523
    if sheet_name == "Seed costs" and row == 35:
        return True                       # the fixture's row 35 lacks the latest_for_vendor formula; a build has it
    return False


class OdfWriterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp(prefix="garden-odswrite-")
        cls.data = os.path.join(cls.folder, "data")
        code, out, err = run("--data-dir", cls.data, "-y", "-q", "data", "import-ods", ODS)
        assert code == 0, out + err
        cls.built = os.path.join(cls.folder, "odf.ods")
        cls.report = []
        connection = db.connect(cls.data, readonly=True)
        try:
            cls.stamp = odswrite.build_workbook_odf(connection, TEMPLATE, cls.built, cls.report)
        finally:
            connection.close()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder)

    def test_every_cell_matches_what_libreoffice_saved(self):
        differences = {name: [cell for cell, _, _ in cells if not known_difference(name, cell)]
                       for name, cells in compare(ODS, self.built).items()}
        self.assertEqual({name: cells[:8] for name, cells in differences.items() if cells}, {})

    def test_every_formula_has_a_stored_result(self):
        """LibreOffice does not recalculate a file it did not save: every result must already be there."""
        self.assertEqual([line for line in self.report if "without a stored result" in line], [])

    def test_the_build_is_stamped_and_pulls_clean(self):
        self.assertEqual(sheet.user_props(self.built)[sheet.PROP_BUILD], self.stamp)
        connection = db.connect(self.data, readonly=True)
        try:
            changes = [change for change in sheet.diff_sheet(connection, self.built) if change[0] == "change"]
        finally:
            connection.close()
        self.assertEqual(changes, [], "sheet pull finds nothing to pull right after a build")

    def test_estimates_are_orange_italic(self):
        document = odswrite.OdsDocument(self.built)
        estimate_styles = [style for style in document.automatic_styles()
                           if (style.get(odswrite.STYLE + "name") or "").startswith("garden-estimate")]
        self.assertTrue(estimate_styles)
        properties = estimate_styles[0].find(odswrite.STYLE + "text-properties")
        self.assertEqual((properties.get(odswrite.FO + "color"), properties.get(odswrite.FO + "font-style")),
                         (odswrite.ESTIMATE_COLOUR, "italic"))

    def test_the_namespaces_formulas_need_are_declared(self):
        import zipfile
        with zipfile.ZipFile(self.built) as archive:
            head = archive.read("content.xml")[:4000].decode("utf-8")
        for prefix in ("of", "ooow", "calcext", "loext"):
            self.assertIn('xmlns:%s="' % prefix, head)

    def test_status_dropdown_and_draft_highlight(self):
        """#13 phase 3: what sheet._status_list and sheet._draft_highlight add through UNO."""
        import zipfile
        from garden import schema
        with zipfile.ZipFile(self.built) as archive:
            content = archive.read("content.xml").decode("utf-8")
            styles = archive.read("styles.xml").decode("utf-8")
        status_list = ";".join("&quot;%s&quot;" % status for status in schema.STATUS_ORDER)
        self.assertIn("cell-content-is-in-list(%s)" % status_list, content)
        self.assertEqual(content.count('calcext:apply-style-name="GP_Draft"'), 4)   # as LibreOffice's build: one per format
        self.assertIn('style:display-name="GP_Draft"', styles)
        self.assertNotIn("Plantings.BN243", content, "formats stretched to the rows other sheets read")

    def test_libreoffice_digits(self):
        self.assertEqual(odsresults.libreoffice_digits(6.643598615916955), "6.64359861591696")
        self.assertEqual(odsresults.libreoffice_digits(4.679500000000001), "4.6795")
        self.assertEqual(odsresults.libreoffice_digits(0), "0")


class FewerAndMoreRowsTest(unittest.TestCase):
    """A garden whose tables are shorter (Plantings) and longer (Varieties, Seed costs) than the template's."""

    def test_rows_are_removed_and_added(self):
        folder = tempfile.mkdtemp(prefix="garden-odswrite-")
        try:
            data = os.path.join(folder, "data")
            code, out, err = run("--data-dir", data, "-y", "-q", "data", "import-ods", ODS)
            self.assertEqual(code, 0, out + err)
            connection = db.connect(data)
            with connection:
                connection.execute("DELETE FROM plantings WHERE ord > (SELECT MIN(ord) + 5 FROM plantings)")
            built = os.path.join(folder, "short.ods")
            report = []
            odswrite.build_workbook_odf(connection, TEMPLATE, built, report)
            connection.close()

            self.assertTrue(any("template row(s) removed" in line for line in report), report)
            self.assertEqual([line for line in report if "without a stored result" in line], [])
            plantings = odswrite.OdsDocument(built).sheet("Plantings")
            self.assertEqual(odswrite.cell_text(plantings.cell(4 + 6, 0)), "", "no seventh planting row")
        finally:
            shutil.rmtree(folder)


try:
    from garden import uno_session
    HAVE_LIBREOFFICE = uno_session.available()
except Exception:
    HAVE_LIBREOFFICE = False


@unittest.skipUnless(HAVE_LIBREOFFICE, "needs LibreOffice and python3-uno")
class SameAsLibreOfficeBuildTest(unittest.TestCase):
    def test_odf_and_uno_builds_agree(self):
        from test_model import libreoffice_version
        folder = tempfile.mkdtemp(prefix="garden-odswrite-")
        try:
            data = os.path.join(folder, "data")
            run("--data-dir", data, "-y", "-q", "data", "import-ods", ODS)
            connection = db.connect(data, readonly=True)
            odf_path, uno_path = os.path.join(folder, "odf.ods"), os.path.join(folder, "uno.ods")
            odswrite.build_workbook_odf(connection, TEMPLATE, odf_path, [])
            with uno_session.Office() as office:
                sheet.build(office, connection, TEMPLATE, uno_path, [])
            connection.close()

            old_rounding = (libreoffice_version() or (99, 0)) < (25, 0)

            def expected(name, cell):
                row = int(cell.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
                if name == "Plantings" and row in LEFTOVER_PLANTING_ROWS:
                    return True
                return old_rounding and name == "Plantings" and row == 22   # LibreOffice 24 rounds 31.5 down
            differences = {name: [cell for cell, _, _ in cells if not expected(name, cell)]
                           for name, cells in compare(uno_path, odf_path).items()}
            self.assertEqual({name: cells[:8] for name, cells in differences.items() if cells}, {})
        finally:
            shutil.rmtree(folder)


if __name__ == "__main__":
    unittest.main()
