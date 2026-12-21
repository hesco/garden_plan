"""#9: garden init (garden.workspace) and plan-year translation in plant enable. Stdlib only, no LibreOffice."""
import datetime as dt
import json
import os, shutil, sqlite3, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import cli, config, db, paths, textio, workspace      # noqa: E402
from test_data import run, ODS                                    # noqa: E402

TODAY = dt.date(2026, 12, 7)


class InitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="garden-init-"))
        self.env = mock.patch.dict(os.environ, {"HOME": os.path.join(self.tmp, "home"),
                                                "XDG_CONFIG_HOME": os.path.join(self.tmp, "home", ".config")})
        self.env.start()
        os.environ.pop("GARDEN_HOME", None)
        self.cwd = os.getcwd()
        os.chdir(self.tmp)                     # not inside the checkout: no ./data, no garden.toml above

    def tearDown(self):
        os.chdir(self.cwd)
        self.env.stop()
        shutil.rmtree(self.tmp)

    def q(self, data, sql, *a):
        con = sqlite3.connect(db.db_path(data))
        try:
            return con.execute(sql, a).fetchall()
        finally:
            con.close()

    # ------------------------------------------------------------ pure functions
    def test_years_and_weeks(self):
        self.assertEqual(workspace.default_year(dt.date(2026, 12, 7)), 2027)
        self.assertEqual(workspace.default_year(dt.date(2027, 3, 1)), 2027)
        self.assertEqual(workspace.week_starts(dt.date(2026, 11, 28)), (dt.date(2026, 11, 23), dt.date(2026, 11, 30)))
        self.assertEqual(workspace.week_starts(dt.date(2026, 11, 30)), (dt.date(2026, 11, 30), dt.date(2026, 12, 7)))
        f = workspace._shift_text
        self.assertEqual(f("winter 2026-27; today (2026-11-28); 2026-12 to 2027-03", 1),
                         "winter 2027-28; today (2027-11-28); 2027-12 to 2028-03")

    def test_plan_settings_2027_reproduces_the_shipped_dates(self):
        base = workspace.read_settings_template(paths.shipped_data())
        out = workspace.plan_settings(base, 2027, dt.date(2026, 11, 28), "04-17", "10-22")    # the example site
        for b, o in zip(base, out):
            self.assertEqual((b["line"], b["a"], b["b"]), (o["line"], o["a"], o["b"]))
        self.assertEqual(workspace.default_start(2027, base, TODAY), TODAY)          # in season: today
        self.assertEqual(workspace.default_start(2029, base, TODAY), dt.date(2028, 11, 28))

    def test_plan_settings_other_year(self):
        base = workspace.read_settings_template(paths.shipped_data())
        out = {r["a"]: r for r in workspace.plan_settings(base, 2029, dt.date(2028, 12, 1), "04-02", "10-30", latitude=40.0)}
        self.assertEqual(out["NOW28"]["b"], "2028-12-01")
        self.assertEqual(out["LSF29"]["b"], "2029-04-02")
        self.assertEqual(out["FFF29"]["b"], "2029-10-30")
        self.assertEqual(out["LSF30"]["b"], "2030-04-02")
        self.assertEqual(out["winter1_stall_start"]["b"], "2028-11-22")
        self.assertIn("winter 2028-29", out["winter1_stall_end"]["c"])
        self.assertIn("yours is 40.0", out["winter1_stall_end"]["c"])
        self.assertNotIn("LSF27", out)

    # ------------------------------------------------------------ create
    def test_create_and_refuse_twice(self):
        target = os.path.join(self.tmp, "Documents", "garden_plan")
        s = workspace.create(target, {"plan.year": 2027, "site.postal_code": "66044", "growing.bag_sizes": "5,10",
                                      "growing.bags_owned": "5:12, 10:2"},
                             start=dt.date(2026, 11, 28), today=TODAY)
        cfg = config.read(s["garden_toml"])
        self.assertEqual(config.get(cfg, "site.postal_code"), "66044")
        self.assertEqual(config.get(cfg, "growing.bag_sizes"), [5, 10])
        self.assertEqual(config.bags_owned(cfg), {5.0: 12, 10.0: 2})
        self.assertEqual(config.get(cfg, "paths.code"), paths.code_root())
        data = s["data"]
        for rel in ("crops/varieties.csv", "crops/crop_reference.json", "seeds/costs.csv", "templates/workbook.ods",
                    "templates/settings.csv", textio.MANIFEST):
            self.assertTrue(os.path.exists(os.path.join(data, rel)), rel)
        self.assertEqual(self.q(data, "SELECT COUNT(*) FROM plantings")[0][0], 0)
        with open(os.path.join(ROOT, "data", textio.MANIFEST), encoding="utf-8") as manifest:
            shipped_varieties = json.load(manifest)["tables"]["varieties"]
        self.assertEqual(self.q(data, "SELECT COUNT(*) FROM varieties")[0][0], shipped_varieties)
        self.assertTrue(os.path.exists(os.path.join(data, "seeds", "records")), "the seed records are shipped too")
        self.assertEqual(self.q(data, "SELECT b FROM settings WHERE a = 'LSF27'")[0][0], "2027-04-17")
        self.assertEqual(sorted(self.q(data, "SELECT cell, value FROM sheet_inputs")),
                         [("A32", "2026-11-30"), ("A5", "2026-11-23")])
        con = db.connect(data, readonly=True)
        self.assertEqual(textio.stale_files(con, data), [], "the text dump matches the new database")
        con.close()
        # remembered as the default garden: found from anywhere
        self.assertEqual(paths.resolve(cwd=self.tmp)[1], target)
        with self.assertRaises(cli.GardenError):
            workspace.create(target, {})

    def test_existing_data_is_kept(self):
        target = os.path.join(self.tmp, "g")
        os.makedirs(os.path.join(target, "data", "crops"))
        with open(os.path.join(target, "data", "crops", "varieties.csv"), "w") as f:
            f.write("mine\n")
        # an unreadable varieties.csv fails the database build: the file is kept, and no garden.toml is left behind
        with self.assertRaises(cli.GardenError):
            workspace.create(target, {"plan.year": 2027}, set_default=False, today=TODAY)
        with open(os.path.join(target, "data", "crops", "varieties.csv")) as f:
            self.assertEqual(f.read(), "mine\n", "never overwritten")
        self.assertFalse(os.path.exists(os.path.join(target, paths.CONFIG_NAME)), "init can be run again")
        # a good existing file is kept and used
        shutil.copy(os.path.join(paths.shipped_data(), "crops", "varieties.csv"),
                    os.path.join(target, "data", "crops", "varieties.csv"))
        s = workspace.create(target, {"plan.year": 2027}, set_default=False, today=TODAY)
        self.assertIn(os.path.join("crops", "varieties.csv"), s["kept"])

    # ------------------------------------------------------------ the command, plan years, --from-ods
    def test_init_command_2028_and_enable(self):
        target = os.path.join(self.tmp, "g2028")
        code, out, err = run("init", target, "--non-interactive", "--year", "2028", "--last-spring-frost", "03-25",
                             "--start-date", "2027-11-28")
        self.assertEqual(code, 0, out + err)
        self.assertIn("LSF28 2028-03-25", out)
        os.chdir(target)
        self.assertEqual(run("init", target, "--non-interactive")[0], cli.ERROR)        # already a garden
        code, out, err = run("plant", "enable", "Napoli", "--window", "LSF28", "--yes")
        self.assertEqual(code, 0, out + err)
        rows = self.q(os.path.join(target, "data"), "SELECT anchor, planting_id FROM plantings ORDER BY ord")
        self.assertEqual({r[0] for r in rows}, {"LSF28"})
        self.assertTrue(all("|LSF28|" in r[1] for r in rows))
        self.assertEqual(run("plant", "enable", "Napoli", "--window", "LSF27", "--yes")[0], cli.ERROR)
        self.assertEqual(run("data", "check", "-q")[0], 0)
        self.assertEqual(run("config", "get", "plan.year")[1].strip(), "2028")

    def test_init_dry_run_and_bad_flag(self):
        target = os.path.join(self.tmp, "dry")
        self.assertEqual(run("init", target, "--non-interactive", "--dry-run")[0], 0)
        self.assertFalse(os.path.exists(target))
        self.assertEqual(run("init", target, "--non-interactive", "--medium", "pots")[0], cli.ERROR)
        self.assertFalse(os.path.exists(os.path.join(target, "garden.toml")))

    def test_questions_and_defaults_as_data(self):
        """#48: a GUI can draw init's form from init.QUESTIONS and init.suggested_defaults."""
        from garden import init
        keys = [question.key for question in init.QUESTIONS]
        self.assertEqual(keys[:2], ["plan.year", "site.postal_code"])
        medium = next(question for question in init.QUESTIONS if question.key == "growing.medium")
        self.assertEqual(medium.choices, ("containers", "ground", "both"))
        self.assertIsNone(next(q for q in init.QUESTIONS if q.key == "units.currency").choices)
        suggestion = init.suggested_defaults({})
        self.assertEqual(suggestion["values"]["site.zone"], "6b")                    # the example site
        self.assertIsNone(suggestion["source"])
        self.assertTrue(suggestion["notes"][0].startswith("No postal code"))
        looked_up = {"values": dict(suggestion["values"], **{"site.zone": "7a"}), "source": "tables", "notes": []}
        answers = init.note_changed_site_values({"site.zone": "7b"}, looked_up)
        self.assertEqual(answers["site.source"], "tables; changed by you: zone")

    def test_a_form_submitted_is_answered_in_full_without_asking(self):
        """#145: what a GUI's form gives, validated, with the suggested defaults for what it leaves out."""
        from garden import init
        answers, notes = init.complete_answers({"plan.year": "2028", "growing.medium": "ground"})
        self.assertEqual(answers["plan.year"], 2028)
        self.assertEqual(answers["growing.medium"], "ground")
        self.assertEqual(answers["site.zone"], "6b")                                 # the example site's default
        self.assertTrue(notes[0].startswith("No postal code"))
        with self.assertRaises(cli.GardenError):
            init.complete_answers({"plan.year": "nineteen"})

    def test_init_from_ods(self):
        target = os.path.join(self.tmp, "fromods")
        code, out, err = run("init", target, "--non-interactive", "--year", "2027", "--no-default", "--from-ods", ODS)
        self.assertEqual(code, 0, out + err)
        data = os.path.join(target, "data")
        self.assertEqual(self.q(data, "SELECT COUNT(*) FROM plantings")[0][0], 239)
        remembered = config.read(paths.user_config_file())
        self.assertNotIn("workspace", remembered.get("default", {}), "--no-default: not the default")
        self.assertEqual(remembered["gardens"], {"fromods": target}, "but in your list of gardens (#211)")


if __name__ == "__main__":
    unittest.main()
