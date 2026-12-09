"""seed_ingest.py output location and `garden data sql` dot-commands. Stdlib only, offline (--html)."""
import os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import cli                                   # noqa: E402
from test_data import run, ODS                           # noqa: E402

PAGE = os.path.join(ROOT, "seed_ingest_example", "rareseeds-com-arugula-wild-rocket.html")
URL = "https://www.rareseeds.com/products/arugula-wild-rocket"


class SeedPathsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="garden-seedpaths-")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    # vendors with a parsed record but no saved page yet (seed_ingest_example/README.md says so)
    PAGE_MISSING = set()                    # every vendor has a saved page (#59, #60)

    def test_every_vendor_has_a_sample(self):
        names = os.listdir(os.path.join(ROOT, "seed_ingest_example"))
        for prefix in ("rareseeds-com-", "johnnyseeds-com-", "shop-seedsavers-org-", "victoryseeds-com-", "amazon-com-"):
            self.assertTrue([n for n in names if n.startswith(prefix) and n.endswith(".json")], prefix)
            has_page = bool([n for n in names if n.startswith(prefix) and n.endswith(".html")])
            self.assertEqual(has_page, prefix not in self.PAGE_MISSING, prefix + ": update PAGE_MISSING and the README")

    def test_fetch_defaults_to_data_local_and_moves_old_cache(self):
        shutil.copytree(os.path.join(ROOT, "scripts"), os.path.join(self.tmp, "scripts"))
        old = os.path.join(self.tmp, "seed_ingest")
        dest = os.path.join(self.tmp, "data", "local", "seed_ingest")
        os.makedirs(old)
        os.makedirs(dest)
        for d, name, text in ((old, "mine.json", "{}"), (old, "same.json", '"old"'), (dest, "same.json", '"new"')):
            with open(os.path.join(d, name), "w") as f:
                f.write(text)
        r = subprocess.run([sys.executable, "seed_ingest.py", "fetch", "--html", PAGE, "--url", URL],
                           cwd=os.path.join(self.tmp, "scripts"), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(sorted(os.listdir(dest)), ["mine.json", "rareseeds-com-arugula-wild-rocket.json", "same.json"])
        with open(os.path.join(dest, "same.json")) as f:
            self.assertEqual(f.read(), '"new"', "never overwritten")
        self.assertEqual(os.listdir(old), ["same.json"], "a clashing file stays where it was")
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "scripts", "seed_ingest")))

    def test_sql_dot_commands(self):
        dd = os.path.join(self.tmp, "data")
        self.assertEqual(run("--data-dir", dd, "data", "import-ods", ODS, "-y", "-q")[0], 0)
        code, out, _ = run("--data-dir", dd, "data", "sql", ".tables")
        self.assertEqual(code, 0)
        self.assertIn("plantings", out.split())
        code, out, _ = run("--data-dir", dd, "data", "sql", ".schema varieties")
        self.assertTrue(out.startswith("CREATE TABLE varieties"))
        self.assertEqual(run("--data-dir", dd, "data", "sql", ".schema nope")[0], cli.ERROR)
        self.assertEqual(run("--data-dir", dd, "data", "sql", ".dump")[0], cli.ERROR)
        self.assertEqual(run("--data-dir", dd, "data", "sql", ".help")[0], 0)


if __name__ == "__main__":
    unittest.main()
