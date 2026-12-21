"""#72: the shopping list: bags by best size (owned vs to buy), soil, seed packets, bought plants."""
import dataclasses
import datetime
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import config, db, model                       # noqa: E402
from garden.model import inputs as plan_inputs             # noqa: E402
from garden.model import shopping                          # noqa: E402
from test_data import run, ODS                             # noqa: E402


class ShoppingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp(prefix="garden-shop-")
        cls.data = os.path.join(cls.folder, "data")
        code, _, error = run("--data-dir", cls.data, "data", "import-ods", ODS, "-y", "-q")
        assert code == 0, error
        connection = db.connect(cls.data, readonly=True)
        cls.inputs = plan_inputs.read_inputs(connection)
        cls.results = model.calculate_from_inputs(cls.inputs)
        connection.close()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder)

    def shop(self, owned=None, seed_costs=None):
        inputs = self.inputs
        if seed_costs is not None:
            inputs = dataclasses.replace(self.inputs, seed_costs=seed_costs)
        return shopping.shopping_list(inputs, self.results, owned)

    def test_bags_needed_are_the_budget_peaks(self):
        """Same peaks as the Budget, for every size in use: nothing planted smaller to fit what you own."""
        budget_peaks = {float(row["bag_size_gal"]): row["peak_bags_in_use"] for row in self.results.budget["bag_sizes"]
                        if row["peak_bags_in_use"]}
        self.assertEqual({line.gallons: line.needed for line in self.shop().bags}, budget_peaks)

    def test_owned_bags_are_subtracted(self):
        lines = {line.gallons: line for line in self.shop({5: 10, 20: 30}).bags}
        self.assertEqual((lines[5.0].needed, lines[5.0].owned, lines[5.0].to_buy), (13, 10, 3))
        self.assertEqual(lines[20.0].to_buy, 0, "owning more than needed buys none")
        self.assertEqual(lines[5.0].cost, 3 * lines[5.0].price_each)

    def test_totals_match_the_budget_when_nothing_is_owned(self):
        shop = self.shop()
        summary = self.results.budget
        self.assertAlmostEqual(shop.soil_new_cost + sum(line.cost for line in shop.bags),
                               summary["bag_totals"]["total_cost"], places=6)
        self.assertAlmostEqual(shop.soil_topup_cost, summary["summary"]["annual_soil_topup_cost"], places=6)
        self.assertFalse(shop.owned_counted)

    def test_seed_packets_cover_the_need_at_the_lowest_price(self):
        variety = "Carrots (variety TBD)"
        costs = [
            {"variety": variety, "vendor": "A", "packet_label": "100 seeds", "seed_count": 100, "price_usd": 2.0,
             "observed_date": "2026-12-01"},
            {"variety": variety, "vendor": "B", "packet_label": "500 seeds", "seed_count": 500, "price_usd": 3.5,
             "observed_date": "2026-12-01"},
            {"variety": variety, "vendor": "B", "packet_label": "500 seeds", "seed_count": 500, "price_usd": 9.0,
             "observed_date": "2025-01-01"},                                    # older price of the same packet
        ]
        carrots = next(line for line in self.shop(seed_costs=costs).seeds if line.variety == variety)
        self.assertEqual(carrots.seeds_needed, 150)
        count, packet = carrots.packets[0]
        self.assertEqual((count, packet["vendor"], carrots.cost), (1, "B", 3.5))
        others = [line for line in self.shop(seed_costs=costs).seeds if line.variety != variety]
        self.assertTrue(all(line.cost is None and "no packet" in line.note for line in others))

    def test_tbd_rows_borrow_a_named_varietys_price_as_an_estimate(self):
        """#82: a TBD row with no packet is priced from a named variety of its crop, kept out of the researched
        total and shown as an estimate, so the gardener can research it."""
        shop = self.shop()
        kale = next(line for line in shop.seeds if line.variety == "Kale (variety TBD)")
        self.assertEqual(kale.estimate_from, "Kale 'Dwarf Siberian'")
        self.assertTrue(kale.cost and kale.note.startswith("estimate: priced from Kale 'Dwarf Siberian'"))
        self.assertIn("Kale (variety TBD) seed: estimated from Kale 'Dwarf Siberian'; research a packet for it",
                      shop.missing_prices)

        self.assertAlmostEqual(shop.total_priced, 1278.53, places=2, msg="the researched total is unchanged")
        self.assertAlmostEqual(shop.total_estimated, sum(line.cost for line in shop.seeds if line.estimate_from))
        self.assertGreater(shop.total_estimated, 0)

        sea_kale = next(line for line in shop.seeds if line.variety == "Sea kale (variety TBD)")
        self.assertEqual((sea_kale.cost, sea_kale.estimate_from), (None, None), "another crop: not borrowed")

    def test_same_crop(self):
        from garden.model.shopping import same_crop
        self.assertTrue(same_crop("Kale (variety TBD)", "Kale 'Dwarf Siberian'"))
        self.assertTrue(same_crop("Good King Henry (variety TBD)", "Good King Henry"))
        self.assertTrue(same_crop("Mustard greens (variety TBD)", "Mustard 'Japanese Giant Red'"))
        self.assertFalse(same_crop("Sea kale (variety TBD)", "Kale 'Dwarf Siberian'"))
        self.assertFalse(same_crop("Kale (variety TBD)", "Tree kale (variety TBD)"))

    def test_bought_plants_and_not_seed(self):
        shop = self.shop()
        plants = {(line.variety, line.kind): line for line in shop.plants}
        self.assertEqual(plants[("Sweet potato (slips, variety TBD)", "slips")].quantity, 26)
        self.assertEqual(plants[("Collards (variety TBD)", "starts")].needed_by, datetime.date(2026, 11, 28))
        self.assertNotIn("Yacon (crown divisions)", [line.variety for line in shop.seeds], "crowns are not seed")

    def test_bags_owned_setting(self):
        self.assertEqual(config._owned("5:12, 7:4"), ["5:12", "7:4"])
        self.assertEqual(config.bags_owned({"growing": {"bags_owned": ["5:12", "7.5:4"]}}), {5.0: 12, 7.5: 4})
        with self.assertRaises(ValueError):
            config._owned("12 five-gallon bags")

    def test_command(self):
        code, out, error = run("--data-dir", self.data, "shop")
        self.assertEqual(code, 0, error)
        self.assertIn("20 gal", out)
        self.assertIn("Plants to buy", out)
        self.assertIn("Total with a researched price: $1,278.53", out)
        self.assertIn("Plus estimates: $26.24 for 5 TBD seed line(s)", out)

    # ------------------------------------------------------- chronological order: what you act on first is on top
    def assert_in_date_order(self, lines, date_of):
        days = [date_of(line) for line in lines]
        dated = [day for day in days if day is not None]
        self.assertEqual(dated, sorted(dated))
        self.assertEqual(days[:len(dated)], dated, "lines with no date come after every dated line")

    def test_bags_by_first_needed(self):
        self.assert_in_date_order(self.shop().bags, lambda line: line.first_needed)

    def test_seed_by_first_sowing(self):
        self.assert_in_date_order(self.shop().seeds, lambda line: line.first_sowing)

    def test_plants_by_needed_by(self):
        self.assert_in_date_order(self.shop().plants, lambda line: line.needed_by)

    def test_same_day_then_by_name_and_no_date_last(self):
        today = datetime.date(2027, 3, 6)
        lines = [shopping.PlantLine("Zucchini", "starts", 1, today), shopping.PlantLine("Asparagus", "crowns", 1, None),
                 shopping.PlantLine("Beets", "starts", 1, today)]
        ordered = shopping.chronological(lines, lambda line: line.needed_by, lambda line: line.variety)
        self.assertEqual([line.variety for line in ordered], ["Beets", "Zucchini", "Asparagus"])



class PackSizesTest(unittest.TestCase):
    """#477: a vendor's pack sizes that share one label are each a packet of their own."""

    NAPOLI_SIZES = [(500000, 1005), (750, 7.15), (5000, 19.85), (25000, 65.5), (100000, 235)]

    def napoli(self, observed_date="2026-12-05", sizes=None):
        return [{"variety": "Napoli", "vendor": "Johnny's Selected Seeds", "packet_label": "Napoli",
                 "seed_count": seed_count, "price_usd": price, "observed_date": observed_date}
                for seed_count, price in (sizes or self.NAPOLI_SIZES)]

    def test_pack_sizes_with_one_label_are_all_kept_and_a_backyard_buys_the_small_packet(self):
        packets = shopping.latest_packets(self.napoli())["Napoli"]

        chosen, cost, note = shopping.cheapest_packets(150, packets)

        self.assertEqual(5, len(packets))
        self.assertEqual([(1, 750)], [(count, packet["seed_count"]) for count, packet in chosen])
        self.assertEqual(7.15, cost)

    def test_the_newest_observation_of_each_size_still_wins(self):
        older = self.napoli("2026-01-10", [(750, 5.95)])
        newer = self.napoli("2026-12-05", [(750, 7.15)])

        packets = shopping.latest_packets(older + newer + older)["Napoli"]

        self.assertEqual([(750, 7.15)], [(packet["seed_count"], packet["price_usd"]) for packet in packets])

if __name__ == "__main__":
    unittest.main()
