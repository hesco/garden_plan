"""Tests for `garden plant` (issue #4). Stdlib only, no LibreOffice."""
import os, shutil, sqlite3, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import cli, db, plant                        # noqa: E402
from test_data import run, ODS                           # noqa: E402


class PlantTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.mkdtemp(prefix="garden-plant-base-")
        assert run("--data-dir", os.path.join(cls.base, "data"), "data", "import-ods", ODS, "-y", "-q")[0] == 0

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="garden-plant-")
        self.dd = os.path.join(self.tmp, "data")
        shutil.copytree(os.path.join(self.base, "data"), self.dd)
        self.g = lambda *a: run("--data-dir", self.dd, *a)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def q(self, sql, *a):
        con = db.connect(self.dd, readonly=True)
        try:
            return con.execute(sql, a).fetchall()
        finally:
            con.close()

    def choices(self, **preferences):
        con = db.connect(self.dd, readonly=True)
        try:
            answers = {"medium": "containers", "bag_sizes": [5, 7, 10], "perennials": True, "start_from": "both"}
            answers.update(preferences)
            return plant.template_choices(con, answers)
        finally:
            con.close()

    def test_answers_filter_the_templates(self):
        """#47: perennials = no leaves perennials out, with the reason; annual-grown tender perennials stay."""
        everything = self.choices()
        self.assertTrue(all(choice["included"] for choice in everything))
        no_perennials = self.choices(perennials=False)
        asparagus = next(choice for choice in no_perennials if choice["crop"] == "Asparagus crowns")
        self.assertFalse(asparagus["included"])
        self.assertEqual(asparagus["reasons"], ["perennial (garden.toml: perennials = no)"])
        jalapeno = next(choice for choice in no_perennials if choice["crop"].startswith("Jalapeno"))
        self.assertTrue(jalapeno["included"], "tender perennial (grown as annual)")

    def test_answers_prefer_how_you_start_plants(self):
        bok_choy = {choice["window"]: choice["preferred"] for choice in self.choices(start_from="starts")
                    if choice["crop"] == "Bok choy (variety TBD)"}
        self.assertEqual([window for window, preferred in bok_choy.items() if preferred], [("LSF27", "transplant")])
        seed = [choice for choice in self.choices(start_from="seed") if choice["window"][1] == "slip"]
        self.assertTrue(seed and all("not seed" in " ".join(choice["warnings"]) for choice in seed))

    def test_answers_check_bag_sizes(self):
        asparagus = next(choice for choice in self.choices() if choice["crop"] == "Asparagus crowns")
        self.assertTrue(asparagus["included"], "a bag you do not own is a purchase, not a reason to leave a crop out")
        self.assertEqual(len(asparagus["warnings"]), 1)
        self.assertIn("on your shopping list", asparagus["warnings"][0])
        roomy = next(choice for choice in self.choices(bag_sizes=[5, 7, 10, 15, 20, 25])
                     if choice["crop"] == "Asparagus crowns")
        self.assertEqual(roomy["warnings"], [])
        ground = next(choice for choice in self.choices(medium="ground") if choice["crop"] == "Asparagus crowns")
        self.assertTrue(all("bag" not in warning or "#7" in warning for warning in ground["warnings"]))

    def test_resolve(self):
        con = db.connect(self.dd, readonly=True)
        self.assertEqual(plant.resolve(con, "Arugula (variety TBD)")[0], "Arugula (variety TBD)")
        self.assertEqual(plant.resolve(con, "Napoli")[0], "Carrots (variety TBD)")          # from date_confidence
        self.assertEqual(plant.resolve(con, "Arugula 'Wild Rocket'")[0], "Arugula (variety TBD)")
        with self.assertRaises(cli.GardenError):
            plant.resolve(con, "Kumquat 'Nagami'")
        con.close()

    def test_enable_new_variety(self):
        code, out, err = self.g("plant", "enable", "Arugula 'Wild Rocket'", "--window", "FFF27", "--yes")
        self.assertEqual(code, 0, out + err)
        rows = self.q("SELECT species_variety, planting_number, planting_id, offset_days, bags_to_plant, status, ord "
                      "FROM plantings WHERE species_variety LIKE 'Arugula ''Wild Rocket''%' ORDER BY ord")
        self.assertEqual([r[3] for r in rows], [-50, -36, -22, -8])
        self.assertEqual({r[5] for r in rows}, {"new"})
        self.assertEqual({r[4] for r in rows}, {0})
        self.assertTrue(all(r[2].startswith("arugulawildrocket|FFF27|") for r in rows), rows)
        # placed right after the arugula rows
        last_arugula = self.q("SELECT MAX(ord) FROM plantings WHERE species_variety LIKE 'Arugula (variety TBD)%'")[0][0]
        nxt = self.q("SELECT MIN(ord) FROM plantings WHERE ord > ? AND species_variety NOT LIKE 'Arugula%'", last_arugula)[0][0]
        self.assertTrue(all(last_arugula < r[6] < nxt for r in rows))
        # never duplicated
        self.assertEqual(self.g("plant", "enable", "Arugula 'Wild Rocket'", "--window", "FFF27", "--yes")[0], cli.NOTHING)
        self.assertEqual(self.g("data", "check")[0], 0)

    def test_enable_successions_interval_and_pairs(self):
        code, out, err = self.g("plant", "enable", "Kale (variety TBD)", "--window", "LSF28", "--successions", "3",
                                "--interval", "10", "--bags", "2", "--yes")
        self.assertEqual(code, 0, out + err)
        rows = self.q("SELECT row_type, planting_number, planting_id, offset_days, bags_to_plant FROM plantings "
                      "WHERE anchor = 'LSF28' AND species_variety LIKE 'Kale%' ORDER BY planting_number, row_type")
        # #1 existed already (kept as is); #2 and #3 added as start-indoors + transplant pairs, 10 days apart
        self.assertEqual([(r[0], r[1], r[3]) for r in rows],
                         [("start indoors", 1, -21), ("transplant", 1, -21), ("start indoors", 2, -11),
                          ("transplant", 2, -11), ("start indoors", 3, -1), ("transplant", 3, -1)])
        self.assertEqual({r[4] for r in rows if r[1] > 1}, {2})
        self.assertEqual(len({r[2] for r in rows if r[1] == 2}), 1, "a pair shares one planting_id")

    def test_dry_run_and_errors(self):
        n = self.q("SELECT COUNT(*) FROM plantings")[0][0]
        self.assertEqual(self.g("plant", "enable", "Napoli", "--dry-run", "--yes")[0], 0)
        self.assertEqual(self.q("SELECT COUNT(*) FROM plantings")[0][0], n)
        self.assertEqual(self.g("plant", "enable", "Napoli", "--window", "XYZ99", "--yes")[0], cli.ERROR)
        self.assertEqual(self.g("plant", "enable", "No such thing", "--yes")[0], cli.ERROR)

    def test_cleanup_keeps_what_it_should(self):
        con = sqlite3.connect(db.db_path(self.dd))
        con.execute("UPDATE plantings SET status = 'planned' WHERE ord = 50 AND COALESCE(bags_to_plant,0) = 0")
        con.execute("UPDATE plantings SET planted_date_actual = '2026-12-01' WHERE ord = 60 AND COALESCE(bags_to_plant,0) = 0")
        con.execute("UPDATE plantings SET notes = 'my note' WHERE ord = 70 AND COALESCE(bags_to_plant,0) = 0")
        con.commit()
        protected = [r[0] for r in con.execute("SELECT ord FROM plantings WHERE ord IN (50, 60, 70) AND COALESCE(bags_to_plant,0) = 0")]
        con.close()
        self.g("plant", "enable", "Napoli", "--yes")
        n_tmpl = self.q("SELECT COUNT(*) FROM planting_templates")[0][0]
        self.assertEqual(self.g("plant", "cleanup")[0], 0)                       # dry run
        self.assertEqual(self.q("SELECT COUNT(*) FROM plantings")[0][0], 240)
        code, out, err = self.g("plant", "cleanup", "--yes")
        self.assertEqual(code, 0, out + err)
        left = self.q("SELECT ord, bags_to_plant, status, planting_id FROM plantings")
        ords = {r[0] for r in left}
        for o in protected:
            self.assertIn(o, ords)
        self.assertTrue(any(r[2] == "new" for r in left), "drafts are kept")
        enabled_ids = {r[3] for r in left if (r[1] or 0) > 0}
        # every row left is enabled, protected, a draft, or the partner of an enabled row
        for o, b, st, pid in left:
            self.assertTrue((b or 0) > 0 or st or o in protected or pid in enabled_ids, (o, b, st, pid))
        self.assertEqual(self.q("SELECT COUNT(*) FROM planting_templates")[0][0], n_tmpl, "templates untouched")
        self.assertEqual(self.g("plant", "cleanup")[0], cli.NOTHING)
        # a removed generic planting comes back from its template
        self.assertEqual(self.g("plant", "enable", "Fenugreek (variety TBD)", "--yes")[0], 0)

    def test_disable_list_status(self):
        self.assertEqual(self.g("plant", "disable", "Beets (variety TBD)")[0], 0)        # dry run
        self.assertTrue(self.q("SELECT COUNT(*) FROM plantings WHERE species_variety LIKE 'Beets%' AND bags_to_plant > 0")[0][0])
        self.assertEqual(self.g("plant", "disable", "Beets (variety TBD)", "--yes")[0], 0)
        self.assertFalse(self.q("SELECT COUNT(*) FROM plantings WHERE species_variety LIKE 'Beets%' AND bags_to_plant > 0")[0][0])
        code, out, _ = self.g("plant", "list", "--enabled")
        self.assertEqual(code, 0)
        self.assertNotIn("Beets", out)
        pid = self.q("SELECT planting_id FROM plantings WHERE row_type = 'start indoors' LIMIT 1")[0][0]
        self.assertEqual(self.g("plant", "status", pid, "--set", "seeded", "--date", "2026-12-02",
                                "--row-type", "start indoors")[0], 0)
        self.assertEqual(self.q("SELECT status, planted_date_actual FROM plantings WHERE planting_id = ? AND row_type = "
                                "'start indoors'", pid), [("seeded", "2026-12-02")])
        self.assertEqual(self.q("SELECT status FROM plantings WHERE planting_id = ? AND row_type = 'transplant'", pid), [(None,)])
        self.assertEqual(self.g("plant", "status", pid, "--set", "sprouted")[0], cli.ERROR)
        code, _, err = self.g("plant", "status", pid, "--set", "in ground")
        self.assertEqual(code, cli.ERROR)
        self.assertIn("direct-sown", err)
        self.assertEqual(self.g("plant", "status", pid, "--set", "transplanted", "--row-type", "transplant")[0], 0)

    def test_legacy_in_ground_status(self):
        from garden import schema
        self.assertEqual(schema.status_from_legacy("in ground", "direct sow"), "direct-sown")
        self.assertEqual(schema.status_from_legacy("in ground", "transplant"), "transplanted")
        self.assertEqual(schema.status_from_legacy("in ground", "start indoors"), "seeded")
        self.assertEqual(schema.status_from_legacy("planned", "transplant"), "planned")
        con = sqlite3.connect(db.db_path(self.dd))
        con.execute("UPDATE plantings SET status = 'in ground' WHERE ord = 10")
        con.commit()
        con.close()
        code, out, _ = self.g("data", "check")
        self.assertEqual(code, 0)
        self.assertIn("is the old value", out)
        self.assertEqual(self.g("plant", "status", "nope|X|0|direct", "--set", "done")[0], cli.ERROR)


if __name__ == "__main__":
    unittest.main()
