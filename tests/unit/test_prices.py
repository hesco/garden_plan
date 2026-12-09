"""#14 (garden prices): list prices per crop and market with sources; set one with provenance."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import db, prices                              # noqa: E402
from garden.db import GardenError                          # noqa: E402
from test_data import run, ODS                             # noqa: E402

KALE = "Kale (variety TBD)"


class PricesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.mkdtemp(prefix="garden-prices-base-")
        code, _, error = run("--data-dir", os.path.join(cls.base, "data"), "data", "import-ods", ODS, "-y", "-q")
        assert code == 0, error

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="garden-prices-")
        self.data = os.path.join(self.tmp, "data")
        shutil.copytree(os.path.join(self.base, "data"), self.data)
        self.connection = db.connect(self.data)

    def tearDown(self):
        self.connection.close()
        shutil.rmtree(self.tmp)

    def row(self, variety):
        return next(row for row in prices.price_table(self.connection) if row["variety"] == variety)

    def test_placeholders_are_marked_as_estimates(self):
        arugula = self.row("Arugula (variety TBD)")
        self.assertTrue(arugula["estimate"])
        self.assertTrue(arugula["farmers_market_basis"].startswith("PLACEHOLDER"))
        self.assertAlmostEqual(arugula["wholesale_usd_per_lb"], 6.67, places=2)

    def test_missing_is_the_research_to_do_list(self):
        without_retail = {row["variety"] for row in prices.price_table(self.connection, missing="retail")}
        self.assertNotIn(KALE, without_retail)
        self.assertIn("Arugula (variety TBD)", without_retail)

    def test_set_records_the_price_per_pound_and_its_source(self):
        change = prices.set_price(self.connection, KALE, "farmers-market", "6", 1.5, source="Peachtree Rd market")
        self.assertEqual(change["new"], (6, 1.5))
        kale = self.row(KALE)
        self.assertAlmostEqual(kale["farmers_market_usd_per_lb"], 4.0)
        self.assertFalse(kale["estimate"])
        self.assertEqual(kale["farmers_market_source"], "Peachtree Rd market")
        provenance = self.connection.execute(
            "SELECT provenance, source FROM provenance WHERE table_name = 'market_prices' AND key = ? "
            "AND \"column\" = 'farmers_market_price_usd'", (KALE,)).fetchone()
        self.assertEqual(provenance, ("user", "Peachtree Rd market"))

    def test_clearing_falls_back_to_the_placeholder(self):
        prices.set_price(self.connection, KALE, "farmers_market", "")
        self.assertTrue(self.row(KALE)["estimate"])

    def test_a_crop_without_a_prices_row_gets_one(self):
        prices.set_price(self.connection, "Kale 'Dwarf Siberian'", "retail", "4.50")
        self.assertAlmostEqual(self.row("Kale 'Dwarf Siberian'")["retail_usd_per_lb"], 4.5)

    def test_refusals(self):
        with self.assertRaisesRegex(GardenError, "channel must be"):
            prices.set_price(self.connection, KALE, "online", "3")
        with self.assertRaisesRegex(GardenError, "must be above 0"):
            prices.set_price(self.connection, KALE, "retail", "-1")
        with self.assertRaisesRegex(GardenError, "did you mean"):
            prices.set_price(self.connection, "Kale", "retail", "3")

    def test_commands(self):
        self.connection.close()
        code, out, error = run("--data-dir", self.data, "prices", "set", KALE, "retail", "3", "--source", "Kroger ad")
        self.assertEqual(code, 0, out + error)
        code, out, error = run("--data-dir", self.data, "prices", "list", "--sources")
        self.assertIn("retail: Kroger ad", out)
        self.connection = db.connect(self.data)


if __name__ == "__main__":
    unittest.main()
