"""#46: `garden seed` puts vendor pages into the database: vendors, dated seed prices, varieties with provenance.
Offline: pages come from seed_ingest_example/ (--html). Stdlib only, no LibreOffice."""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import cli, db, paths, seed, webfetch  # noqa: E402
from test_data import run, ODS                              # noqa: E402

SAMPLES = os.path.join(ROOT, "seed_ingest_example")
KALE_PAGE = os.path.join(SAMPLES, "rareseeds-com-kale-dwarf-siberian.html")
KALE_URL = "https://www.rareseeds.com/products/kale-dwarf-siberian"
AMAZON_RECORD = os.path.join(SAMPLES, "amazon-com-b07crsdh11.json")


class GardenSeedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = tempfile.mkdtemp(prefix="garden-seed-template-")
        code, _, error = run("--data-dir", os.path.join(cls.template, "data"), "data", "import-ods", ODS, "-y", "-q")
        assert code == 0, error

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.template)

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="garden-seed-")
        shutil.copytree(os.path.join(self.template, "data"), os.path.join(self.folder, "data"))
        self.data = os.path.join(self.folder, "data")

    def tearDown(self):
        shutil.rmtree(self.folder)

    def garden(self, *arguments):
        return run("--data-dir", self.data, *arguments)

    def query(self, sql, *parameters):
        connection = sqlite3.connect(os.path.join(self.data, "local", "garden.sqlite"))
        try:
            return connection.execute(sql, parameters).fetchall()
        finally:
            connection.close()

    def fetch_kale(self):
        code, out, error = self.garden("seed", "fetch", "--html", KALE_PAGE, "--url", KALE_URL, "--no-images")
        self.assertEqual(code, 0, error)
        record = os.path.join(self.data, "local", "seed_ingest", "rareseeds-com-kale-dwarf-siberian.json")
        self.assertTrue(os.path.exists(record), out)
        return record

    def test_a_page_with_no_product_writes_no_record(self):
        """#59: a challenge or placeholder page (Seed Savers sent one) gives a note, not an empty record."""
        empty_page = os.path.join(self.folder, "challenge.html")
        with open(empty_page, "w") as page_file:
            page_file.write("<html><head><title></title></head><body><div id='challenge'></div></body></html>")
        code, out, error = self.garden("seed", "fetch", "--html", empty_page, "--url", "https://shop.example/mizuna")
        self.assertIn("no product found", out + error)
        self.assertIn("garden seed fetch --html saved.html --url https://shop.example/mizuna", out + error)
        records = os.path.join(self.data, "local", "seed_ingest")
        self.assertFalse(os.path.isdir(records) and [name for name in os.listdir(records) if name.endswith(".json")])

    # ------------------------------------------------------------------------------------------ apply
    def test_new_variety_takes_page_values_then_the_crops_profile(self):
        record = self.fetch_kale()
        code, out, error = self.garden("seed", "apply", record, "--name", "Kale 'Test Siberian'")
        self.assertEqual(code, 0, error)
        self.assertIn("(new)", out)

        row = self.query("SELECT days_to_harvest, thin_to_in, plants_per_bag, est_yield_lb_per_plant, "
                         "bag_size_min_gal, date_confidence FROM varieties WHERE variety = ?", "Kale 'Test Siberian'")[0]
        days_to_harvest, thin_to, plants, pounds_per_plant, bag_minimum, confidence = row
        self.assertEqual((days_to_harvest, thin_to), (50, 8))                     # from the page
        self.assertEqual((plants, pounds_per_plant), (5, 0.4))                     # derived: thinned closer than generic
        self.assertEqual(bag_minimum, 5)                                           # inherited from Kale (variety TBD)
        self.assertIn("unlisted fields from 'Kale (variety TBD)'", confidence)

        provenance = dict(self.query("SELECT \"column\", provenance FROM provenance WHERE key = ?", "Kale 'Test Siberian'"))
        self.assertEqual(provenance["days_to_harvest"], "researched")
        self.assertEqual(provenance["plants_per_bag"], "estimated")
        self.assertEqual(provenance["bag_size_min_gal"], "estimated")

        self.assertEqual(self.query("SELECT COUNT(*) FROM seed_costs WHERE variety = ?", "Kale 'Test Siberian'")[0][0], 1)
        self.assertEqual(self.garden("data", "check")[0], 0)

    def test_applying_again_adds_nothing_and_existing_varieties_are_kept(self):
        record = self.fetch_kale()
        self.assertEqual(self.garden("seed", "apply", record, "--name", "Kale 'Twice'")[0], 0)
        code, out, _ = self.garden("seed", "apply", record, "--name", "Kale 'Twice'")
        self.assertEqual(code, 0)
        self.assertIn("seed costs rows added: 0", out)
        self.assertIn("left unchanged", out)
        self.assertEqual(self.query("SELECT COUNT(*) FROM seed_costs WHERE variety = ?", "Kale 'Twice'")[0][0], 1)

    def test_marketplace_records_need_a_name(self):
        connection = sqlite3.connect(os.path.join(self.data, "local", "garden.sqlite"))
        try:
            with open(AMAZON_RECORD, encoding="utf-8") as record_file:
                record = json.load(record_file)
            with self.assertRaises(seed.GardenError):
                seed.apply_records(connection, [record], paths.crop_reference(self.data))
        finally:
            connection.close()

    # ------------------------------------------------------------------------------------- fill, rename
    def test_fill_blanks_never_overwrites(self):
        record = self.fetch_kale()
        self.assertEqual(self.garden("seed", "apply", record, "--name", "Kale 'Gaps'")[0], 0)
        connection = sqlite3.connect(os.path.join(self.data, "local", "garden.sqlite"))
        with connection:
            connection.execute("UPDATE varieties SET root_depth_in = NULL, days_to_harvest = 77 WHERE variety = ?",
                               ("Kale 'Gaps'",))
        connection.close()

        code, out, error = self.garden("seed", "fill", "--variety", "Kale 'Gaps'")
        self.assertEqual(code, 0, error)
        self.assertIn("1 blank(s) filled", out)
        root_depth, days_to_harvest = self.query("SELECT root_depth_in, days_to_harvest FROM varieties WHERE variety = ?",
                                                 "Kale 'Gaps'")[0]
        self.assertIsNotNone(root_depth)
        self.assertEqual(days_to_harvest, 77, "a value already there is kept")
        self.assertEqual(self.garden("seed", "fill", "--variety", "Kale 'Gaps'")[0], cli.NOTHING)

    def test_rename_follows_the_variety_into_plantings(self):
        self.assertEqual(self.garden("plant", "enable", "Kale 'Dwarf Siberian'", "--window", "LSF27", "--yes")[0], 0)
        code, out, error = self.garden("seed", "rename", "Kale 'Dwarf Siberian'", "Kale 'Siberian'")
        self.assertEqual(code, 0, error)
        self.assertEqual(self.query("SELECT COUNT(*) FROM varieties WHERE variety = 'Kale ''Siberian'''")[0][0], 1)
        self.assertGreater(self.query("SELECT COUNT(*) FROM plantings WHERE species_variety LIKE 'Kale ''Siberian''%'")[0][0], 0)
        self.assertEqual(self.query("SELECT COUNT(*) FROM plantings WHERE species_variety LIKE 'Kale ''Dwarf%'")[0][0], 0)
        self.assertEqual(self.garden("seed", "rename", "Kale 'Siberian'", "Kale (variety TBD)")[0], cli.ERROR)

    # ------------------------------------------------------------------------------------- vendor photos
    def test_product_photos_from_a_saved_page_and_by_download(self):
        """A page saved with its images gives the first photo from PAGE_files/; the others are downloaded (mocked)."""
        saved_page = os.path.join(self.folder, "Kale.html")
        shutil.copyfile(KALE_PAGE, saved_page)
        os.makedirs(os.path.join(self.folder, "Kale_files"))
        with open(os.path.join(self.folder, "Kale_files", "kale_dwarf_siberian.jpg"), "wb") as image:
            image.write(b"saved by the browser")

        downloaded = []

        def fake_download(url, *args, **kwargs):
            downloaded.append(url)
            return b"downloaded", None, "image/jpeg"

        with mock.patch.object(webfetch, "get_bytes", fake_download), \
                mock.patch.object(webfetch, "allowed", lambda url: True), \
                mock.patch.object(seed.time, "sleep", lambda seconds: None):
            code, out, error = self.garden("seed", "fetch", "--html", saved_page, "--url", KALE_URL)
        self.assertEqual(code, 0, error)
        self.assertIn("photos: 3 kept of 3 found", out)
        self.assertEqual(len(downloaded), 2, "the saved copy is used for the first photo")

        record_path = os.path.join(self.data, "local", "seed_ingest", "rareseeds-com-kale-dwarf-siberian.json")
        with open(record_path, encoding="utf-8") as record_file:
            record = json.load(record_file)
        first = record["image_files"][0]
        self.assertEqual((first["file"], first["credit"]),
                         (os.path.join("images", "rareseeds-com-kale-dwarf-siberian", "1.jpg"),
                          "\u00a9 Baker Creek Heirloom Seeds"))
        with open(os.path.join(self.data, "local", "seed_ingest", first["file"]), "rb") as image:
            self.assertEqual(image.read(), b"saved by the browser")

        code, out, error = self.garden("seed", "apply", record_path, "--name", "Kale 'Pictured'")
        self.assertEqual(code, 0, error)
        self.assertIn("vendor photos linked to the variety: 3", out)
        stored = self.query("SELECT file, vendor FROM variety_photos WHERE variety = ? ORDER BY file", "Kale 'Pictured'")
        self.assertEqual(stored[0], (os.path.join("local", "seed_ingest", "images",
                                                  "rareseeds-com-kale-dwarf-siberian", "1.jpg"),
                                     "Baker Creek Heirloom Seeds"), "stored relative to the data folder")

        connection = db.connect(self.data, readonly=True)                # what the report's variety pages read
        try:
            photos = seed.variety_photos(connection, self.data)
        finally:
            connection.close()
        self.assertEqual(len(photos["Kale 'Pictured'"]), 3)
        self.assertTrue(os.path.isabs(photos["Kale 'Pictured'"][0]["file"]))

        self.assertEqual(self.garden("seed", "rename", "Kale 'Pictured'", "Kale 'Photographed'")[0], 0)
        self.assertEqual(self.query("SELECT COUNT(*) FROM variety_photos WHERE variety = ?", "Kale 'Photographed'")[0][0], 3)

    def test_no_images_keeps_none(self):
        self.fetch_kale()                                        # --no-images
        record_path = os.path.join(self.data, "local", "seed_ingest", "rareseeds-com-kale-dwarf-siberian.json")
        with open(record_path, encoding="utf-8") as record_file:
            self.assertNotIn("image_files", json.load(record_file))

    # ---------------------------------------------------------------------------- the old script's wrapper
    def test_seed_ingest_script_fetches_and_points_to_garden(self):
        environment = dict(os.environ, GARDEN_HOME=self.data, PYTHONPATH=ROOT)
        script = os.path.join(ROOT, "scripts", "seed_ingest.py")
        fetched = subprocess.run([sys.executable, script, "fetch", "--html", KALE_PAGE, "--url", KALE_URL],
                                 capture_output=True, text=True, env=environment)
        self.assertEqual(fetched.returncode, 0, fetched.stdout + fetched.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.data, "local", "seed_ingest",
                                                    "rareseeds-com-kale-dwarf-siberian.json")))
        replaced = subprocess.run([sys.executable, script, "apply", "x.ods", "y.json"], capture_output=True, text=True,
                                  env=environment)
        self.assertNotEqual(replaced.returncode, 0)
        self.assertIn("garden seed apply", replaced.stderr)


if __name__ == "__main__":
    unittest.main()
