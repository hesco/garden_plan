"""#102: data-entry forms in `garden serve`. The forms send JSON to the API; these tests check the API routes the
seed form uses, and that the pages carry the forms with every value escaped."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import api, webview                             # noqa: E402
from test_data import run, ODS                              # noqa: E402

SAVED_PAGE = os.path.join(ROOT, "seed_ingest_example", "rareseeds-com-arugula-wild-rocket.html")
SAVED_PAGE_URL = "https://www.rareseeds.com/products/arugula-wild-rocket"


class FormsTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="garden-forms-")
        self.data = os.path.join(self.folder, "data")
        code, out, err = run("--data-dir", self.data, "-y", "-q", "data", "import-ods", ODS)
        self.assertEqual(code, 0, out + err)

    def tearDown(self):
        shutil.rmtree(self.folder)

    def call(self, method, path, body=None):
        return api.handle(method, api.API_PREFIX + path, self.data, {}, body)

    def read_saved_page(self):
        with open(SAVED_PAGE, encoding="utf-8") as page_file:
            return self.call("POST", "/seeds/read", {"url": SAVED_PAGE_URL, "html": page_file.read()})

    # ------------------------------------------------------------------------ seeds
    def test_a_saved_page_gives_a_record_to_check(self):
        status, data = self.read_saved_page()

        self.assertEqual(status, 200, data)
        self.assertEqual(data["record_file"], "rareseeds-com-arugula-wild-rocket.json")
        self.assertEqual([offer["price_usd"] for offer in data["record"]["offers"]], [3.25])
        self.assertEqual(data["suggested_name"], "Arugula 'Wild Rocket'")
        self.assertNotIn("_folder", data["record"], "no file system paths in the reply")

    def test_apply_previews_then_saves(self):
        record_file = self.read_saved_page()[1]["record_file"]

        status, preview = self.call("POST", "/seeds/apply", {"record_file": record_file})
        self.assertEqual(status, 200, preview)
        self.assertFalse(preview["applied"])
        self.assertEqual(preview["variety"], "Arugula 'Wild Rocket'")
        self.assertEqual(len(preview["offers"]), 1)

        status, applied = self.call("POST", "/seeds/apply", {"record_file": record_file, "confirm": True})
        self.assertEqual(status, 200, applied)
        self.assertTrue(applied["applied"])
        self.assertTrue(any("seed costs rows added" in line for line in applied["lines"]))

    def test_apply_reads_only_records_by_name(self):
        status, data = self.call("POST", "/seeds/apply", {"record_file": "../../garden.toml", "confirm": True})
        self.assertEqual(status, 400)
        self.assertIn("file name", data["error"])
        self.assertEqual(self.call("POST", "/seeds/apply", {"record_file": "nothing.json"})[0], 404)

    def test_read_needs_an_address(self):
        status, data = self.call("POST", "/seeds/read", {"html": "<html></html>"})
        self.assertEqual(status, 400)
        self.assertIn("'url' is required", data["error"])

    # ------------------------------------------------------------------------ pages
    def test_plan_page_has_the_forms(self):
        status, page = webview.render("/", self.data)
        self.assertEqual(status, 200)
        self.assertIn("Add to the plan", page)
        self.assertIn("recordStatus(this)", page)
        self.assertIn("Disable a variety", page)
        self.assertIn("<option>Kale &#x27;Dwarf Siberian&#x27;</option>", page, "variety names are escaped")

    def test_seeds_page_offers_a_saved_page(self):
        status, page = webview.render("/seeds", self.data)
        self.assertEqual(status, 200)
        self.assertIn("type='file'", page)
        self.assertIn("readSeedPage()", page)

    def test_no_script_string_runs_over_a_line(self):
        """A '\\n' written as a real line break inside a JavaScript string stops the whole script (it did once)."""
        for number, line in enumerate(webview.SCRIPT.splitlines(), 1):
            code = line.split("//")[0] if "://" not in line else line
            quotes = code.replace('\\"', "").count('"')
            self.assertEqual(quotes % 2, 0, "unbalanced quotes on script line %d: %s" % (number, line))

    def test_the_script_puts_answers_on_the_page_as_text(self):
        self.assertIn("textContent", webview.SCRIPT)
        self.assertNotIn("innerHTML", webview.SCRIPT, "vendor text must never become HTML")


if __name__ == "__main__":
    unittest.main()
