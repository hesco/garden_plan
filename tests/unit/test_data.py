"""Tests for `garden data` (issue #3). Stdlib only: python3 -m unittest discover -s tests

The maintainer's 2027 workbook in the repo root is the fixture."""
import contextlib, io, os, shutil, sqlite3, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import cli, db, schema, textio, imp_ods, check          # noqa: E402
from garden.odsread import read_ods                                   # noqa: E402

ODS = os.path.join(ROOT, "tests", "fixtures", "garden_plan_2027.ods")   # frozen copy of the 2027 workbook


def run(*argv):
    """(exit code, stdout, stderr) of `garden argv...`."""
    o, e = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
        code = cli.main(list(argv))
    return code, o.getvalue(), e.getvalue()


def tree(root):
    out = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x != "backup"]
        for f in files:
            if f.endswith((".sqlite", ".tmp")):
                continue
            p = os.path.join(d, f)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, root)] = fh.read()
    return out


def db_contents(root):
    con = db.connect(root, readonly=True)
    out = {t: db.table_rows(con, t) for t in schema.TABLES}
    con.close()
    return out


class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items, cls.report = imp_ods.read_workbook(ODS)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="garden-test-")
        self.dd = os.path.join(self.tmp, "data")
        self.g = lambda *a: run("--data-dir", self.dd, *a)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def imported(self):
        code, out, err = self.g("data", "import-ods", ODS, "--yes")
        self.assertEqual(code, 0, out + err)

    # ------------------------------------------------------------ import
    def test_import_counts(self):
        code, out, _ = self.g("data", "import-ods", ODS, "--dry-run")
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(db.db_path(self.dd)), "dry run must not write")
        self.imported()
        con = db.connect(self.dd, readonly=True)
        c = db.counts(con)
        self.assertEqual(c["plantings"], 239)
        self.assertEqual(c["planting_templates"], 239)
        self.assertEqual(c["varieties"], 80)
        self.assertEqual(c["market_prices"], 57)
        self.assertEqual(c["seed_costs"], 43)
        self.assertEqual(c["seed_vendors"], 3)
        self.assertEqual(c["local_data"], 445)
        self.assertEqual(db.user_version(con), schema.SCHEMA_VERSION)

    def test_import_is_lossless(self):
        """Every typed, non-formula cell of an imported table is in the database or listed in the report."""
        sheets = read_ods(ODS, imp_ods.SHEETS)
        tables = {"Varieties": ("variety", "varieties"), "Market Prices": ("variety", "market_prices"),
                  "Seed vendors": ("vendor", "seed_vendors"), "Seed costs": ("observed_date", "seed_costs"),
                  "Plantings": ("species_variety", "plantings"), "Local data": ("sheet", "local_data")}
        unmapped = " ".join(self.report)
        for sheet, (key, t) in tables.items():
            rows = sheets[sheet]
            h = next(i for i, r in enumerate(rows) if r and r[0][0] == key)
            names = [c[0] for c in rows[h]]
            data = [r for r in rows[h + 1:] if r and r[0][0] not in (None, "")]
            self.assertEqual(len(data), len(self.items[t]))
            for r, d in zip(data, self.items[t]):
                for j, (v, isf) in enumerate(r):
                    if isf or v is None:
                        continue
                    name = names[j] if j < len(names) else None
                    if sheet == "Local data" and name == "value" and \
                            "RECONCILED: Local data %s / %s / %s:" % (d["sheet"], d["key"], d["column"]) in unmapped:
                        continue                 # changed on purpose, and reported
                    if name in d:
                        self.assertEqual(imp_ods._s(v), d[name], (sheet, name))
                    else:
                        self.assertIn(repr(name) if name else "no header", unmapped, (sheet, j, v))
        # Settings: every typed non-formula cell in A:C
        st = {d["line"]: d for d in self.items["settings"]}
        for i, r in enumerate(sheets["Settings"]):
            for n, (v, isf) in zip("abc", r[:3]):
                if v is not None and not isf:
                    self.assertEqual(st[i + 1][n], imp_ods._s(v))

    def test_view_start_dates_captured(self):
        got = {(d["sheet"], d["cell"]): d["value"] for d in self.items["sheet_inputs"]}
        self.assertEqual(got, {("Weekly", "A5"): "2026-11-23", ("Budget", "A32"): "2026-11-30"})

    def test_planting_key_unique(self):
        keys = [tuple(d[k] for k in schema.PLANTING_KEY) for d in self.items["plantings"]]
        self.assertEqual(len(keys), len(set(keys)))

    def test_provenance(self):
        prov = self.items["provenance"]
        self.assertTrue(prov)
        self.assertTrue({p["provenance"] for p in prov} <= schema.VALID_PROVENANCE)
        by = {(p["table_name"], p["key"], p["column"]): p["provenance"] for p in prov}
        # vendor page value -> researched; inherited from a generic row -> estimated
        self.assertEqual(by[("varieties", "Arugula 'Wild Rocket'", "annual_perennial")], "researched")
        self.assertEqual(by[("varieties", "Arugula 'Wild Rocket'", "bag_size_min_gal")], "estimated")
        self.assertEqual(by[("varieties", "Arugula (variety TBD)", "days_to_harvest")], "estimated")
        self.assertEqual(by[("market_prices", "Arugula (variety TBD)", "wholesale_price_usd")], "researched")
        # every non-empty variety value has one
        for d in self.items["varieties"]:
            for c in schema.VARIETY_COLS[1:]:
                if d.get(c) is not None and c != "date_confidence":
                    self.assertIn(("varieties", d["variety"], c), by)

    def test_reimport_is_idempotent(self):
        self.imported()
        self.assertEqual(self.g("data", "dump")[0], 0)
        first = tree(self.dd)
        self.imported()
        self.assertEqual(self.g("data", "dump")[0], cli.NOTHING)
        self.assertEqual(tree(self.dd), first)
        self.assertTrue(os.listdir(os.path.join(self.dd, "local", "backup")), "re-import must back up first")

    def test_import_needs_yes_when_db_exists(self):
        self.imported()
        with mock.patch.object(sys.stdin, "isatty", return_value=False):
            code, _, err = self.g("data", "import-ods", ODS)
        self.assertEqual(code, cli.ERROR)
        self.assertIn("--yes", err)

    # ------------------------------------------------------------ dump / load
    def test_round_trip_byte_identical(self):
        self.imported()
        before = db_contents(self.dd)
        self.assertEqual(self.g("data", "dump")[0], 0)
        t1 = tree(self.dd)
        os.remove(db.db_path(self.dd))
        code, out, err = self.g("data", "load")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(db_contents(self.dd), before, "load must rebuild exactly what import produced")
        self.assertEqual(self.g("data", "dump", "--check")[0], 0)
        self.assertEqual(self.g("data", "dump")[0], cli.NOTHING)
        self.assertEqual(tree(self.dd), t1)

    def test_dump_check_detects_stale(self):
        self.imported()
        self.g("data", "dump")
        con = sqlite3.connect(db.db_path(self.dd))
        con.execute("UPDATE plantings SET bags_to_plant = 3 WHERE ord = 10")
        con.commit()
        con.close()
        code, out, _ = self.g("data", "dump", "--check")
        self.assertEqual(code, cli.PROBLEMS)
        self.assertIn("local/plan/plantings.csv", out)
        # load --replace now refuses to discard the change without --yes
        with mock.patch.object(sys.stdin, "isatty", return_value=False):
            self.assertEqual(self.g("data", "load")[0], cli.ERROR)
        self.assertEqual(self.g("data", "load", "--yes")[0], 0)
        self.assertEqual(self.g("data", "dump", "--check")[0], 0)

    def test_load_merge(self):
        self.imported()
        self.g("data", "dump")
        p = textio.table_path("varieties", self.dd)
        with open(p, encoding="utf-8") as f:
            text = f.read()
        text = text.replace("10,Alpine strawberry 'Regina',perennial,0,3,7,",
                            "10,Alpine strawberry 'Regina',perennial,0,3,9,", 1)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        con = sqlite3.connect(db.db_path(self.dd))   # a row only in the database survives a merge
        con.execute("INSERT INTO seed_vendors (vendor) VALUES ('Local swap')")
        con.commit()
        con.close()
        self.assertEqual(self.g("data", "load", "--merge")[0], 0)
        con = db.connect(self.dd, readonly=True)
        self.assertEqual(con.execute("SELECT bag_size_preferred_gal FROM varieties WHERE variety = ?",
                                     ("Alpine strawberry 'Regina'",)).fetchone()[0], 9)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM seed_vendors").fetchone()[0], 4)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM seed_costs").fetchone()[0], 43, "no duplicate rows")

    def test_load_rejects_duplicate_keys_and_unknown_columns(self):
        self.imported()
        self.g("data", "dump")
        p = textio.table_path("plantings", self.dd)
        with open(p, encoding="utf-8") as f:
            lines = f.read().splitlines(True)
        with open(p, "w", encoding="utf-8") as f:
            f.writelines(lines + [lines[1]])
        code, _, err = self.g("data", "load", "--yes")
        self.assertEqual(code, cli.ERROR)
        self.assertIn("duplicate key", err)
        with open(p, "w", encoding="utf-8") as f:
            f.writelines([lines[0].rstrip("\n") + ",bogus\n"] + [l.rstrip("\n") + ",\n" for l in lines[1:]])
        code, _, err = self.g("data", "load", "--yes")
        self.assertEqual(code, cli.ERROR)
        self.assertIn("bogus", err)

    def test_load_older_text_missing_column(self):
        """Text from an older schema that lacks a column loads with that column empty."""
        self.imported()
        self.g("data", "dump")
        p = textio.table_path("seed_vendors", self.dd)
        with open(p, encoding="utf-8") as f:
            rows = [l.rstrip("\n").split(",") for l in f]
        i = rows[0].index("first_recorded")
        with open(p, "w", encoding="utf-8") as f:
            f.writelines(",".join(r[:i] + r[i + 1:]) + "\n" for r in rows)
        self.assertEqual(self.g("data", "load", "--yes")[0], 0)
        con = db.connect(self.dd, readonly=True)
        self.assertEqual(con.execute("SELECT COUNT(first_recorded) FROM seed_vendors").fetchone()[0], 0)

    def test_text_round_trip_values(self):
        for col, v in [("bags_to_plant", 2), ("est_yield_lb_per_plant", 0.1), ("est_yield_lb_per_plant", 2.0),
                       ("weight_g", 1e-05), ("price_usd", 1005), ("sku", "007"), ("notes", "3"),
                       ("spacing_in", "n/a"), ("spacing_in", "007"), ("spacing_in", "1.50"), ("value", "3.0")]:
            self.assertEqual(textio.coerce(col, textio.fmt(v)), v, (col, v))
            self.assertEqual(type(textio.coerce(col, textio.fmt(v))), type(v), (col, v))

    def test_fresh_clone_loads_shared_data_quietly(self):
        """A clone has data/ but not data/local/: load works, no manifest warnings, plan tables empty."""
        self.imported()
        self.g("data", "dump")
        with open(os.path.join(self.dd, "manifest.json"), encoding="utf-8") as f:
            self.assertNotIn("plantings", f.read())
        shutil.rmtree(os.path.join(self.dd, "local"))
        code, out, err = self.g("data", "load")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("WARNING", err)
        con = db.connect(self.dd, readonly=True)
        c = db.counts(con)
        self.assertEqual((c["varieties"], c["plantings"]), (80, 0))

    # ------------------------------------------------------------ check
    def test_check_reports_seven_pairs_out_of_sync(self):
        self.imported()
        code, out, _ = self.g("data", "check")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("pair out of sync"), 7, out)
        self.assertIn("0 error(s)", out)

    def test_check_errors(self):
        self.imported()
        con = sqlite3.connect(db.db_path(self.dd))
        con.execute("UPDATE plantings SET status = 'sprouted', planted_date_actual = '2027-02-30' WHERE ord = 10")
        con.execute("UPDATE plantings SET species_variety = 'Kumquat — seed' WHERE ord = 20")
        con.execute("UPDATE settings SET b = '2028-03-20' WHERE a = 'LSF27'")
        con.execute("INSERT INTO seed_costs (observed_date, variety, vendor, price_usd) VALUES ('2099-01-01', 'Nope', 'Nobody', 10)")
        con.execute("UPDATE provenance SET provenance = 'guessed' WHERE key = 'Arugula (variety TBD)' AND \"column\" = 'spacing_in'")
        con.commit()
        con.close()
        code, out, _ = self.g("data", "check")
        self.assertEqual(code, cli.PROBLEMS)
        for s in ["unknown status 'sprouted'", "'2027-02-30' is not a valid", "crop 'Kumquat' missing",
                  "anchor LSF27 is dated 2028-03-20", "vendor 'Nobody'", "in the future", "orphan cost",
                  "'guessed' is not one of"]:
            self.assertIn(s, out)

    # ------------------------------------------------------------ migrate / schema / sql / cli
    def test_migrate(self):
        self.imported()
        self.g("data", "dump")
        before = tree(self.dd)
        self.assertEqual(self.g("data", "migrate")[0], cli.NOTHING)
        # turn the database into a real v1 one: seed_costs and local_data without "ord"
        con = sqlite3.connect(db.db_path(self.dd))
        for t, cols in (("seed_costs", schema.COST_COLS), ("local_data", schema.LOCAL_COLS)):
            q = ", ".join('"%s"' % c for c in cols)
            con.executescript('CREATE TABLE x AS SELECT %s FROM %s ORDER BY ord; DROP TABLE %s; ALTER TABLE x RENAME TO %s;'
                              % (q, t, t, t))
        con.execute("PRAGMA user_version = 1")
        con.commit()
        con.close()
        self.assertEqual(self.g("data", "check")[0], cli.ERROR)   # refuses an old database
        self.assertEqual(self.g("data", "migrate", "--dry-run")[0], 0)
        code, out, err = self.g("data", "migrate")
        self.assertEqual(code, 0, out + err)
        self.assertIn("before-migrate", out)
        con = db.connect(self.dd, readonly=True)
        self.assertEqual(db.user_version(con), schema.SCHEMA_VERSION)
        con.close()
        self.assertEqual(self.g("data", "dump")[0], cli.NOTHING, "migrated v1 data dumps exactly as before")
        self.assertEqual(tree(self.dd), before)
        # no path -> clear error
        con = sqlite3.connect(db.db_path(self.dd))
        con.execute("PRAGMA user_version = 0")
        con.commit()
        con.close()
        code, _, err = self.g("data", "migrate")
        self.assertEqual(code, cli.ERROR)
        self.assertIn("No migration", err)

    def test_sql_is_read_only(self):
        self.imported()
        code, out, _ = self.g("data", "sql", "SELECT COUNT(*) AS n FROM plantings WHERE bags_to_plant > 0")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[0], "n")
        code, _, err = self.g("data", "sql", "DELETE FROM plantings")
        self.assertEqual(code, cli.ERROR)
        con = db.connect(self.dd, readonly=True)
        self.assertEqual(db.counts(con)["plantings"], 239)

    def test_version_from_git(self):
        from garden.version import pep440, describe
        self.assertEqual(pep440("0.12.0"), "0.12.0")
        self.assertEqual(pep440("0.12.0-3-gb701399"), "0.12.0.post3+gb701399")
        # pre-release tags (#216), in an order Python packaging agrees with
        self.assertEqual(pep440("0.76.0-rc1"), "0.76.0rc1")
        self.assertEqual(pep440("0.76.0-beta.2-1-gdeadbee"), "0.76.0b2.post1+gdeadbee")
        self.assertEqual(pep440("0.76.0-alpha"), "0.76.0a0")
        self.assertEqual(pep440("0.76.0-alpha-rc01"), "0.76.0a0.dev1")
        self.assertEqual(pep440("0.76.0-alpha-rc01-3-gabc1234-dirty"), "0.76.0a0.dev1+3.gabc1234.dirty")
        self.assertEqual(pep440("v1.2-10-gabcdef0-dirty"), "1.2.post10+gabcdef0.dirty")
        self.assertEqual(pep440("b701399"), "0+gb701399")
        code, out, _ = run("--version")
        self.assertEqual((code, out.strip()), (0, "garden " + describe()))

    def test_one_module_per_command(self):
        """garden TARGET SUB lives in garden/TARGET_SUB.py (dashes become underscores); garden doctor in doctor.py."""
        import importlib
        for target, (_, mods) in cli.TARGETS.items():
            for m in mods:
                mod = importlib.import_module("garden." + m)
                if hasattr(mod, "SUBCOMMANDS"):      # one module, several subcommands made from data (garden log TYPE)
                    self.assertEqual(mod.TARGET, target)
                    self.assertTrue(m.startswith(target + "_"), m)
                    for command in mod.SUBCOMMANDS:
                        for attr in ("NAME", "HELP", "add_arguments", "run"):
                            self.assertTrue(hasattr(command, attr), (m, command, attr))
                    continue
                expect = target if mod.NAME is None else "%s_%s" % (target, mod.NAME.replace("-", "_"))
                self.assertEqual(m, expect)
                self.assertEqual(mod.TARGET, target)
                for attr in ("HELP", "add_arguments", "run"):
                    self.assertTrue(hasattr(mod, attr), (m, attr))

    def test_save(self):
        import subprocess
        if not shutil.which("git"):
            self.skipTest("git not installed")
        G = lambda *a: subprocess.run(["git", "-C", self.tmp] + list(a), capture_output=True, text=True, check=True).stdout
        G("init", "-q")
        G("config", "user.email", "t@example.org")
        G("config", "user.name", "t")
        # --init-local makes a second repository (data/local); give git an identity that does not depend on the
        # machine's ~/.gitconfig, so the test passes in CI's empty home too
        test_identity = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org",
                         "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org"}
        identity = mock.patch.dict(os.environ, test_identity)
        identity.start()
        self.addCleanup(identity.stop)
        with open(os.path.join(self.tmp, ".gitignore"), "w") as f:
            f.write("data/local/\n")
        self.imported()
        code, out, err = self.g("save", "-m", "first save")
        self.assertEqual(code, 0, out + err)
        self.assertIn("first save", G("log", "--format=%s"))
        tracked = G("ls-files").split()
        self.assertIn("data/crops/varieties.csv", tracked)
        self.assertFalse([t for t in tracked if t.startswith("data/local/")], "the plan is not committed here")
        self.assertTrue(os.listdir(os.path.join(self.dd, "local", "backup")), "plan archived")
        self.assertEqual(self.g("save", "--no-commit")[0], 0)                      # archives again, commits nothing
        code, out, err = self.g("save", "--init-local")
        self.assertEqual(code, 0, out + err)
        local = subprocess.run(["git", "-C", os.path.join(self.dd, "local"), "ls-files"], capture_output=True, text=True).stdout
        self.assertIn("plan/plantings.csv", local)
        self.assertNotIn("garden.sqlite", local)
        self.assertEqual(self.g("save")[0], cli.NOTHING)
        con = sqlite3.connect(db.db_path(self.dd))
        con.execute("UPDATE plantings SET bags_to_plant = 4 WHERE ord = 10")
        con.commit()
        con.close()
        code, out, _ = self.g("save")
        self.assertEqual(code, 0)
        self.assertIn("Committed your plan", out)
        self.assertNotIn("Committed shared data", out)

    def test_doctor(self):
        from garden import doctor
        self.imported()
        code, out, _ = self.g("doctor", "--quick")
        self.assertIn(code, (0, cli.PROBLEMS))
        self.assertIn("database schema v%d" % schema.SCHEMA_VERSION, out)
        self.assertEqual("not running inside a virtualenv" in out, not doctor.in_virtualenv())
        self.assertEqual(code == cli.PROBLEMS, "FAIL" in out)
        con = sqlite3.connect(db.db_path(self.dd))
        con.execute("PRAGMA user_version = 1")
        con.commit()
        con.close()
        code, out, _ = self.g("doctor", "--quick")
        self.assertEqual(code, cli.PROBLEMS)
        self.assertIn("garden data migrate", out)
        # #48: the same checks as data, for a GUI
        findings = doctor.diagnose(self.dd, quick=True)
        schema_finding = next(finding for finding in findings if "database schema" in finding.text)
        self.assertEqual((schema_finding.level, schema_finding.how_to_fix), ("fail", "garden data migrate"))

    def test_doctor_closes_its_database(self):
        """garden serve calls doctor.diagnose on every visit to its health page: each connection must be closed."""
        from unittest import mock
        from garden import doctor
        self.imported()
        opened = []
        real_connect = db.connect

        def recording_connect(*args, **kwargs):
            connection = real_connect(*args, **kwargs)
            opened.append(connection)
            return connection

        with mock.patch.object(db, "connect", recording_connect):
            doctor.diagnose(self.dd, quick=True)

        self.assertTrue(opened)
        for connection in opened:
            with self.assertRaises(sqlite3.ProgrammingError):     # "Cannot operate on a closed database."
                connection.execute("SELECT 1")

    def test_schema_and_usage(self):
        code, out, _ = run("data", "schema")
        self.assertEqual(code, 0)
        self.assertIn("CREATE TABLE plantings", out)
        self.assertEqual(run("data", "frobnicate")[0], cli.USAGE)
        self.assertEqual(run()[0], cli.USAGE)
        self.assertNotIn("images", cli.PLANNED)                  # built in #77
        self.assertEqual(self.g("data", "check")[0], cli.ERROR)  # no database yet
        # global switches work before or after the target
        self.imported()
        self.assertEqual(run("data", "check", "-q", "--data-dir", self.dd)[0], 0)


if __name__ == "__main__":
    unittest.main()
