"""`garden sheet` acceptance tests (issue #10, and the acceptance test of #3): needs LibreOffice + python3-uno.

import-ods -> sheet template -> sheet build must reproduce the source workbook as LibreOffice recalculates it.
Run: python3 -m unittest tests.test_sheet  (about 2 minutes; skipped without soffice/uno).
The report-level check (every value of the legacy report, from its frozen values) is tests/acceptance_report.sh."""
import os, shutil, sqlite3, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import cli, db, sheet                      # noqa: E402
from garden.odsread import read_ods                     # noqa: E402
from test_data import run, ODS                          # noqa: E402
import compare_ods                                      # noqa: E402

try:
    import uno  # noqa: F401
    HAVE_LO = bool(shutil.which("soffice"))
except ImportError:
    HAVE_LO = False

# deliberate differences from the source (see HANDOFF): every Seed costs row now uses the newest formula
# (28.349523 g/oz; row 35 had a typed value where the latest_for_vendor formula belongs), and import reconciles 5
# stale Local data rows with their cells the way the legacy capture would
EXPECTED = {"Seed costs": {"J12", "J13", "J14", "J15", "J16", "M35", "N35"},
            "Local data": {"D29", "D34", "D40", "D43", "D74"},
            "Columns": {"C81"}}        # status values: new ... direct-sown (2026-12-06)


# The odf writer (#13), the default: it removes the source's leftover formula rows below the Plantings table (rows
# 244-247, no data in them), and it stores garden's results, which round row 22's 31.5-day winter delay as
# LibreOffice 25 does; LibreOffice 24, recalculating the source here, rounds it down.
LEFTOVER_PLANTING_CELLS = {"%s%d" % (column, row) for row in range(244, 248) for column in ("AE", "AF", "AH", "AJ")}
ROW_22_CELLS = {"AH22", "AJ22", "AK22", "AS22", "AX22", "AY22"}


def expected_differences():
    from test_model import libreoffice_version
    plantings = set(LEFTOVER_PLANTING_CELLS)
    if (libreoffice_version() or (99, 0)) < (25, 0):
        plantings |= ROW_22_CELLS
    return dict(EXPECTED, Plantings=plantings)


def uno_edit(path, edits):
    from garden.uno_session import Office
    with Office() as lo:
        d = lo.load(path)
        S = d.getSheets()
        for sname, ref, v in edits:
            c = S.getByName(sname).getCellRangeByName(ref)
            c.setValue(v) if isinstance(v, (int, float)) else c.setFormula(v)
        d.calculateAll()
        lo.save(d, path)
        d.close(True)


@unittest.skipUnless(HAVE_LO, "needs LibreOffice (soffice) and python3-uno")
class SheetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="garden-sheet-")
        cls.dd = os.path.join(cls.tmp, "data")
        g = lambda *a: run("--data-dir", cls.dd, *a)
        cls.g = staticmethod(g)
        assert g("data", "import-ods", ODS, "-y")[0] == 0
        code, out, err = g("sheet", "template", ODS)
        assert code == 0, out + err
        code, out, err = g("sheet", "build")
        assert code == 0, out + err
        cls.built = os.path.join(cls.dd, "local", "out", "garden_plan_2027.ods")
        cls.pristine = os.path.join(cls.tmp, "built.ods")
        shutil.copy(cls.built, cls.pristine)
        # the source as LibreOffice computes it now (its stored values can be stale)
        from garden.uno_session import Office
        cls.recalc = os.path.join(cls.tmp, "source_recalc.ods")
        with Office() as lo:
            d = lo.load(ODS)
            d.calculateAll()
            lo.save(d, cls.recalc)
            d.close(True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def setUp(self):
        shutil.copy(self.pristine, self.built)

    def test_template_holds_no_data(self):
        from garden import imp_ods
        items, _ = imp_ods.read_workbook(os.path.join(self.dd, "templates", "workbook.ods"))
        for t in ("varieties", "market_prices", "seed_vendors", "seed_costs", "plantings", "local_data", "sheet_inputs"):
            self.assertEqual(items[t], [], t)
        self.assertFalse([s for s in items["settings"] if s["a"] or s["b"] or s["c"]])

    def test_build_reproduces_source(self):
        diffs = compare_ods.compare(self.recalc, self.built)
        got = {name: {c for c, _, _ in d} for name, d in diffs.items()}
        self.assertEqual(got, expected_differences(), {n: d[:5] for n, d in diffs.items()})
        # Weekly and Budget are exact, not merely close
        self.assertEqual(compare_ods.compare(self.recalc, self.built, ["Weekly", "Budget"]), {})

    def test_build_stamp_and_status(self):
        self.assertIn(sheet.PROP_BUILD, sheet.user_props(self.built))
        self.assertEqual(self.g("sheet", "status")[0], cli.NOTHING)

    def test_pull_round_trip_and_guards(self):
        uno_edit(self.built, [("Plantings", "B6", 3), ("Plantings", "BO6", "seeded"), ("Plantings", "BP6", "2026-12-01"),
                              ("Varieties", "K5", 120), ("Settings", "B7", "2027-03-25")])
        code, out, _ = self.g("sheet", "status")
        self.assertEqual(code, 0)
        self.assertIn("5 edit(s)", out)
        self.assertEqual(self.g("sheet", "build")[0], cli.ERROR, "build must not discard un-pulled edits")
        self.assertEqual(self.g("sheet", "pull", "--dry-run")[0], 0)
        code, out, err = self.g("sheet", "pull")
        self.assertEqual(code, 0, out + err)
        con = db.connect(self.dd, readonly=True)
        self.assertEqual(con.execute("SELECT bags_to_plant, status, planted_date_actual FROM plantings WHERE ord = 20")
                         .fetchone(), (3, "seeded", "2026-12-01"))
        self.assertEqual(con.execute("SELECT b FROM settings WHERE a = 'LSF27'").fetchone()[0], "2027-03-25")
        self.assertEqual(con.execute("SELECT provenance FROM provenance WHERE key = ? AND \"column\" = 'days_to_harvest'",
                                     ("Alpine strawberry 'Regina'",)).fetchone()[0], "user")
        con.close()
        self.assertEqual(self.g("sheet", "status")[0], cli.NOTHING)
        # the database moves on after the build: pull refuses unless --force
        c = sqlite3.connect(db.db_path(self.dd))
        c.execute("UPDATE plantings SET notes = 'changed' WHERE ord = 30")
        c.commit()
        c.close()
        uno_edit(self.built, [("Plantings", "B7", 1)])
        self.assertEqual(self.g("sheet", "pull")[0], cli.ERROR)
        self.assertEqual(self.g("sheet", "pull", "--force")[0], 0)
        # put the database back for the other tests
        self.assertEqual(self.g("data", "import-ods", ODS, "-y")[0], 0)

    def test_build_adds_rows_beyond_template(self):
        """More plantings than the template has formula rows: rows are added with formulas, pair_check covers them."""
        extra = os.path.join(self.tmp, "extra")
        shutil.copytree(self.dd, extra, ignore=shutil.ignore_patterns("out", "backup"))
        c = sqlite3.connect(db.db_path(extra))
        c.execute("INSERT INTO plantings SELECT ord + 5000, species_variety, bags_to_plant, row_type, planting_number + 10,"
                  " planting_id, succession_interval_days, start_method, anchor, offset_days, notes,"
                  " days_to_harvest_override, harvest_window_days_override, indoor_lead_days_override, status,"
                  " planted_date_actual FROM plantings WHERE ord <= 50")
        c.commit()
        c.close()
        out = os.path.join(self.tmp, "extra.ods")
        code, o, e = run("--data-dir", extra, "sheet", "build", "-o", out)
        self.assertEqual(code, 0, o + e)
        rows = read_ods(out, ["Plantings"])["Plantings"]
        hdr = [c[0] for c in rows[3]]
        last = rows[4 + 239 + 5 - 1]
        self.assertEqual(last[0][0], rows[8][0][0])                          # row 248 = copy of row 9's input
        self.assertTrue(last[hdr.index("action_date")][1], "formula copied to the added row")
        self.assertEqual(last[hdr.index("action_date")][0], rows[8][hdr.index("action_date")][0])
        from garden.uno_session import Office
        with Office() as lo:
            d = lo.load(out)
            f = d.getSheets().getByName("Plantings").getCellRangeByName("AW5").getFormula()
            d.close(True)
        self.assertIn("$J$5:$J$427", f)       # #4: pair_check covers every row the views read

    def test_enable_cleanup_build(self):
        """#4: enable adds highlighted rows, cleanup shrinks Plantings, Weekly/Budget do not move."""
        work = os.path.join(self.tmp, "plan4")
        shutil.copytree(self.dd, work, ignore=shutil.ignore_patterns("out", "backup"))
        g = lambda *a: run("--data-dir", work, *a)
        self.assertEqual(g("plant", "enable", "Arugula 'Wild Rocket'", "--window", "FFF27", "--yes", "-q")[0], 0)
        self.assertEqual(g("plant", "cleanup", "--yes", "-q")[0], 0)
        n = db.connect(work, readonly=True).execute("SELECT COUNT(*) FROM plantings").fetchone()[0]
        out = os.path.join(self.tmp, "plan4.ods")
        code, o, e = g("sheet", "build", "-o", out)
        self.assertEqual(code, 0, o + e)
        self.assertEqual(compare_ods.compare(self.pristine, out, ["Weekly", "Budget"]), {})
        rows = [r for r in read_ods(out, ["Plantings"])["Plantings"][4:] if r and r[0][0]]
        self.assertEqual(len(rows), n)
        from garden.uno_session import Office
        with Office() as lo:
            d = lo.load(out)
            sh = d.getSheets().getByName("Plantings")
            fmts = sh.getPropertyValue("ConditionalFormats").getConditionalFormats()
            firsts = {f.getByIndex(0).getPropertyValue("StyleName") for f in fmts}
            d.close(True)
        self.assertEqual(firsts, {sheet.DRAFT_STYLE})

    def test_report_build_guards(self):
        """report build: refuses un-pulled workbook edits unless --force (dry runs: no PDF made)."""
        code, out, err = self.g("report", "build", "--dry-run")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Would write the report", out)
        uno_edit(self.built, [("Plantings", "B6", 17)])
        code, out, err = self.g("report", "build", "--dry-run")
        self.assertEqual(code, cli.ERROR)
        self.assertIn("garden sheet pull", err)
        self.assertEqual(self.g("report", "build", "--dry-run", "--force")[0], 0)

if __name__ == "__main__":
    unittest.main()
