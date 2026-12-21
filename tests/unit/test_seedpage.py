"""#46: the seed-page parser (garden.seedpage) against the saved vendor pages in seed_ingest_example/.

Each saved page must give the record stored beside it. The stored records were made by fetching the live page, which
for Shopify shops also reads the product JSON: its description carries HTML tags that become spaces. So descriptions
are compared without whitespace, and only as far as the shorter one goes (both are cut at 600 characters). The
retrieval date and method are not compared."""
import glob
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import seedpage                                 # noqa: E402

SAMPLES = os.path.join(ROOT, "seed_ingest_example")
NOT_COMPARED = {"retrieved", "retrieved_via"}


def without_whitespace(text):
    return "".join((text or "").split())


def comparable(record):
    """The record without the retrieval fields and without the description (compared on its own)."""
    record = {key: value for key, value in record.items() if key not in NOT_COMPARED}
    product = dict(record.get("product", {}))
    product.pop("description", None)
    record["product"] = product
    return record


def same_description(first, second):
    first, second = without_whitespace(first), without_whitespace(second)
    shorter = min(len(first), len(second))
    return first[:shorter] == second[:shorter]


class SeedPageTest(unittest.TestCase):
    def test_every_saved_page_gives_its_stored_record(self):
        compared = 0
        for page_path in sorted(glob.glob(os.path.join(SAMPLES, "*.html"))):
            record_path = page_path[:-len(".html")] + ".json"
            if not os.path.exists(record_path):
                continue
            with open(record_path, encoding="utf-8") as record_file:
                stored = json.load(record_file)
            with open(page_path, encoding="utf-8", errors="replace") as page_file:
                parsed = seedpage.parse_page(page_file.read(), stored["source_url"])
            with self.subTest(page=os.path.basename(page_path)):
                self.assertEqual(comparable(parsed), comparable(stored))
                self.assertTrue(same_description(parsed["product"]["description"],
                                                 stored["product"]["description"]))
            compared += 1
        self.assertGreaterEqual(compared, 20, "most saved pages have a stored record")

    def test_packet_sizes_and_lengths(self):
        self.assertEqual(seedpage.packet_size("200 seeds"), (200, None))
        self.assertEqual(seedpage.packet_size("1/4 oz"), (None, 7.087))
        self.assertEqual(seedpage.packet_size("1 1/2 lb"), (None, 680.389))
        self.assertEqual(seedpage.inches("⅛ in"), 0.125)
        self.assertEqual(seedpage.inches("2.5 cm"), 0.984)
        self.assertEqual(seedpage.inches_midpoint("1/4-1/2 inch"), 0.375)
        self.assertEqual(seedpage.find_seeds_per_lb("Avg. 181,650 seeds/lb")["num"], 181650)

    def test_product_images(self):
        page = ('<html><head><meta property="og:image" content="//www.rareseeds.com/cdn/shop/files/a.jpg?v=1&width=1200">'
                '</head><body><p>x</p></body></html>')
        self.assertEqual(seedpage.parse_page(page, "https://www.rareseeds.com/products/a")["images"],
                         ["https://www.rareseeds.com/cdn/shop/files/a.jpg?v=1&width=800"])      # Shopify CDN at 800 px
        self.assertEqual(seedpage.parse_page(page, "https://www.amazon.com/dp/B0")["images"], [],
                         "marketplace pictures are seller uploads: not kept")
        product = {"image": [{"url": "/1.jpg"}, "https://shop.example/2.jpg", "https://shop.example/2.jpg?x=1",
                             "https://shop.example/3.jpg", "https://shop.example/4.jpg"]}
        images = seedpage.product_images({}, [product], {}, "shop.example", "https://shop.example/p/a")
        self.assertEqual(images, ["https://shop.example/1.jpg", "https://shop.example/2.jpg",
                                  "https://shop.example/3.jpg"], "absolute, no repeats, at most 3")

    def test_sizes_listed_on_the_page_name_the_offers(self):
        """#60 (Victory Seed): structured offers all named after the product; the sizes are listed on the page.
        A made-up page of that shape (the shop's own page is to be saved from a browser as a fixture)."""
        offers = "".join('{"@type":"Offer","name":"Grano Onion","sku":"%d","price":"%s"},' % (index, price)
                         for index, price in enumerate(("3.45", "5.45", "9.45", "18.45")))
        page = ('<html><head><script type="application/ld+json">{"@type":"Product","name":"Grano Onion","offers":[%s]}'
                '</script></head><body><h1>Grano Onion</h1><p>Choose a variant:</p><ul><li>Packet</li>'
                '<li>1/4 ounce</li><li>1 ounce</li><li>4 ounces</li></ul><p>110 days.</p></body></html>'
                % offers.rstrip(","))
        record = seedpage.parse_page(page, "https://shop.example/products/grano-onion")
        self.assertEqual([offer["label"] for offer in record["offers"]], ["Packet", "1/4 ounce", "1 ounce", "4 ounces"])
        self.assertEqual([offer["weight_g"] for offer in record["offers"]], [None, 7.087, 28.35, 113.398])

    def test_listed_sizes_need_the_same_count(self):
        self.assertIsNone(seedpage.listed_sizes("Sizes: Packet 1 ounce", 3))
        self.assertEqual(seedpage.listed_sizes("Choose: 250 seeds 1,000 seeds 5,000 seeds", 3),
                         ["250 seeds", "1,000 seeds", "5,000 seeds"])

    def test_record_file_name(self):
        self.assertEqual(seedpage.record_file_name("https://www.rareseeds.com/products/arugula-wild-rocket"),
                         "rareseeds-com-arugula-wild-rocket")

    def test_the_buy_box_price_wins_over_the_menu(self):
        """#147: Amazon's "Under $10" menu came first in the text, and every Amazon page parsed to $10.00."""
        page = ('<p>Shop Under $10</p><p>{"desktop_buybox_group_1":[{"displayPrice":"$12.99",'
                '"priceAmount":12.99,"currencySymbol":"$"}]}</p><p>Price: $12.99</p>')
        offers = seedpage.parse_page(page, "https://www.amazon.com/dp/B0")["offers"]
        self.assertEqual([offer["price_usd"] for offer in offers], [12.99])

    def test_menu_and_promotion_amounts_are_not_prices(self):
        promotions = "Shop Under $10\nGet $60 off\nPay $0.00 upon approval\nGet a $60 Amazon Gift Card\n"
        self.assertEqual(seedpage.first_price_in_text(promotions + "Price: $3.95", "x")[0]["price_usd"], 3.95)

    def test_no_price_when_only_promotions_are_left(self):
        """#5: never emit a price when none was parsed; the record says "price" is missing."""
        self.assertEqual(seedpage.first_price_in_text("Shop Under $10\nSave $5 today", "x"), [])
        record = seedpage.parse_page("<p>Mizuna seeds</p><p>Shop Under $10</p>", "https://shop.example/mizuna")
        self.assertIn("price", record["missing"])


if __name__ == "__main__":
    unittest.main()


class SuiteCommercePageTest(unittest.TestCase):
    """#59: Seed Savers Exchange runs on SuiteCommerce. Its page shows size buttons and a price range, not a price
    per size, and names the shop "Shop SCS site" in og:site_name."""

    def setUp(self):
        page = os.path.join(SAMPLES, "shop-seedsavers-org-mizuna-organic-asian-green.html")
        with open(page, encoding="utf-8") as page_file:
            self.record = seedpage.parse_page(page_file.read(),
                                              "https://shop.seedsavers.org/mizuna-organic-asian-green")

    def test_vendor_comes_from_the_title_not_the_placeholder(self):
        self.assertEqual(self.record["vendor"]["name"], "Seed Savers Exchange")

    def test_each_size_button_is_an_offer_with_a_matched_price(self):
        offers = [(item["label"], item["price_usd"], item["seed_count"]) for item in self.record["offers"]]
        self.assertEqual(offers, [("Packet 200 seeds", 4.25, 200), ("Bulk 1/2oz", 9.35, 8000)])
        self.assertTrue(all(item["price_matched_by_range"] == "4.25-9.35" for item in self.record["offers"]))

    def test_matched_prices_are_marked_estimated_in_the_cost_note(self):
        from garden import seed
        note = seed.seed_cost_note(self.record, self.record["offers"][0])
        self.assertIn("price ESTIMATED", note)

    def test_facts_from_the_specifications_list(self):
        facts = self.record["facts"]
        self.assertEqual(facts["latin_name"]["text"], "Brassica rapa")
        self.assertEqual((facts["days_to_maturity"]["num"], facts["days_to_maturity"]["baby"]), (40, 21))
        self.assertEqual(facts["row_spacing_in"]["num"], 18.0)
        self.assertEqual(facts["thin_to_in"]["num"], 9.0)
        self.assertEqual(self.record["product"]["crop_guess"], "Mizuna Asian Green")


class VictorySeedPageTest(unittest.TestCase):
    """#60: Victory Seed names every price option after the product and lists the sizes on the page; it writes
    lengths in words and opens the description with the days to maturity."""

    def setUp(self):
        page = os.path.join(SAMPLES, "victoryseeds-com-texas-early-grano-502-prr-onion.html")
        with open(page, encoding="utf-8") as page_file:
            self.record = seedpage.parse_page(page_file.read(),
                                              "https://victoryseeds.com/products/texas-early-grano-502-prr-onion")

    def test_sizes_on_the_page_name_the_offers(self):
        offers = [(item["label"], item["price_usd"]) for item in self.record["offers"]]
        self.assertEqual(offers, [("Packet", 3.45), ("1/4 ounce", 5.45), ("1 ounce", 9.45), ("4 ounces", 18.45)])

    def test_lengths_written_in_words(self):
        self.assertEqual(self.record["facts"]["row_spacing_in"]["num"], 14.0)
        self.assertEqual(self.record["facts"]["thin_to_in"]["num"], 4.0)

    def test_days_opening_the_description(self):
        self.assertEqual(self.record["facts"]["days_to_maturity"]["num"], 110)

    def test_crop_from_the_last_word_and_the_breadcrumb(self):
        product = self.record["product"]
        self.assertEqual((product["crop_guess"], product["cultivar_guess"]), ("Onion", "Texas Early Grano 502 PRR"))

    def test_number_words_only_before_a_unit(self):
        self.assertEqual(seedpage.with_digits_for_number_words("one of twelve to sixteen inches"),
                         "one of 12 to 16 inches")


class FerryMorseTest(unittest.TestCase):
    """#431: a Ferry-Morse page (Shopify, read in a browser 2026-12-20), with and without the shop's product JSON."""

    URL = "https://ferrymorse.com/products/watermelon-sugar-baby-organic-seeds"

    def setUp(self):
        with open(os.path.join(SAMPLES, "ferrymorse-com-watermelon-sugar-baby-organic-seeds.html"), encoding="utf-8") as page:
            self.page = page.read()
        with open(os.path.join(ROOT, "tests", "fixtures", "ferrymorse_watermelon_sugar_baby_shop.json"),
                  encoding="utf-8") as shop:
            self.shop = json.load(shop)

    def test_a_decimal_depth_is_read_whole(self):
        record = seedpage.parse_page(self.page, self.URL)
        self.assertEqual(0.5, record["facts"]["planting_depth_in"]["num"])

    def test_the_packet_size_is_not_part_of_the_cultivar(self):
        record = seedpage.parse_page(self.page, self.URL, shop_json=self.shop)
        self.assertEqual(("Watermelon", "Sugar Baby"),
                         (record["product"]["crop_guess"], record["product"]["cultivar_guess"]))

    def test_without_the_shop_json_the_common_name_splits_the_name(self):
        record = seedpage.parse_page(self.page, self.URL)
        self.assertEqual(("Watermelon", "Sugar Baby"),
                         (record["product"]["crop_guess"], record["product"]["cultivar_guess"]))

    def test_an_approximate_seed_count_counts(self):
        record = seedpage.parse_page(self.page, self.URL, shop_json=self.shop)
        self.assertEqual((12, 1.9, "0821", 4.95), tuple(record["offers"][0][key]
                                                         for key in ("seed_count", "weight_g", "sku", "price_usd")))

    def test_spacing_in_feet_apart_in_rows(self):
        facts = seedpage.parse_page(self.page, self.URL)["facts"]
        self.assertEqual((60, 72), (facts["spacing_in"]["num"], facts["row_spacing_in"]["num"]))

class OutsidePrideTest(unittest.TestCase):
    """#434: an Outsidepride page (read in a browser 2026-12-20): sizes and prices on lines of their own."""

    URL = "https://www.outsidepride.com/seed/herb-seed/purslane/purslane-golden.html"

    def setUp(self):
        path = os.path.join(SAMPLES, "outsidepride-com-purslane-golden-html.html")
        with open(path, encoding="utf-8") as page:
            self.record = seedpage.parse_page(page.read(), self.URL)
        self.facts = self.record["facts"]

    def test_each_size_is_an_offer_with_its_bare_price(self):
        self.assertEqual([(5000, 4.99), (10000, 8.99)],
                         [(offer["seed_count"], offer["price_usd"]) for offer in self.record["offers"]])

    def test_the_germination_time_is_not_the_days_to_maturity(self):
        self.assertEqual(17.5, self.facts["days_to_germination"]["num"])
        self.assertNotIn("days_to_maturity", self.facts)

    def test_labelled_facts_on_their_own_lines(self):
        self.assertEqual(("annual", 10.5, 0, "Portulaca oleracea sativa", 28),
                         (self.facts["annual_perennial"]["value"], self.facts["spacing_in"]["num"],
                          self.facts["planting_depth_in"]["num"], self.facts["latin_name"]["text"],
                          self.facts["indoor_lead_days"]["num"]))


class GaeasBlessingTest(unittest.TestCase):
    """#440: Gaea's Blessing Seeds' Giant Winter Spinach (saved by @hesco 2026-12-20): facts written in sentences."""

    URL = ("https://gaeasblessing.com/products/gaeas-blessing-seeds-spinach-seeds-3-0g-giant-winter-spinach-non-gmo-"
           "seeds-with-easy-to-follow-planting-instructions-open-pollinated-heirloom-95-germination-rate")

    def setUp(self):
        path = os.path.join(SAMPLES, "gaeasblessing-com-giant-winter-spinach.html")
        with open(path, encoding="utf-8") as page:
            self.record = seedpage.parse_page(page.read(), self.URL)
        self.facts = self.record["facts"]

    def test_price_and_sku(self):
        self.assertEqual([("GB-GWSOS", 5.99)], [(offer["sku"], offer["price_usd"]) for offer in self.record["offers"]])

    def test_crop_and_cultivar_leave_out_the_latin_name(self):
        self.assertEqual(("Spinach", "Giant Winter", "Spinacia oleracea"),
                         (self.record["product"]["crop_guess"], self.record["product"]["cultivar_guess"],
                          self.facts["latin_name"]["text"]))

    def test_facts_written_in_sentences(self):
        self.assertEqual((45, 1, 5, 15),
                         (self.facts["days_to_maturity"]["num"], self.facts["spacing_in"]["num"],
                          self.facts["thin_to_in"]["num"], self.facts["row_spacing_in"]["num"]))

    def test_days_to_sprout_on_a_packet_is_germination_not_maturity(self):
        packet_back = "<main><p>Days to Sprout</p><p>7-21 days</p><p>Sun</p><p>Full</p></main>"
        facts = seedpage.parse_page(packet_back, "https://gaeasblessing.com/")["facts"]
        self.assertEqual(14, facts["days_to_germination"]["num"])
        self.assertNotIn("days_to_maturity", facts)


class GaeasBlessingFruitTest(unittest.TestCase):
    """#450: Gaea's Blessing's dragon fruit (a ProductGroup with Red and White variants) and passion fruit."""

    DRAGONFRUIT = ("https://gaeasblessing.com/products/gaeas-blessing-dragonfruit-seeds-pitaya-heirloom-non-gmo-seeds-"
                   "with-planting-instructions-untreated-open-pollinated-red")
    PASSION_FRUIT = ("https://gaeasblessing.com/products/gaeas-blessing-seeds-passion-fruit-seeds-heirloom-non-gmo-seeds-"
                     "with-easy-to-follow-instructions-passiflora-edulis-90-germination-rate")

    def parse(self, name, url):
        with open(os.path.join(SAMPLES, name + ".html"), encoding="utf-8") as page:
            return seedpage.parse_page(page.read(), url)

    def test_a_product_groups_variants_are_its_offers(self):
        record = self.parse("gaeasblessing-com-dragonfruit", self.DRAGONFRUIT)
        self.assertEqual([("GB-DRGNR", 5.99), ("GB-DRGNW", 5.99)],
                         [(offer["sku"], offer["price_usd"]) for offer in record["offers"]])
        self.assertTrue(record["offers"][0]["label"].endswith("- Red"))

    def test_dragon_fruit_facts(self):
        facts = self.parse("gaeasblessing-com-dragonfruit", self.DRAGONFRUIT)["facts"]
        self.assertEqual((22, 0, "Selenicereus undatus"),
                         (facts["days_to_germination"]["num"], facts["planting_depth_in"]["num"],
                          facts["latin_name"]["text"]))

    def test_passion_fruit_facts(self):
        record = self.parse("gaeasblessing-com-passion-fruit", self.PASSION_FRUIT)
        facts = record["facts"]
        self.assertEqual((49, 0.375, 132, 105, "Passiflora edulis"),
                         (facts["indoor_lead_days"]["num"], facts["planting_depth_in"]["num"],
                          facts["spacing_in"]["num"], facts["days_to_maturity"]["num"], facts["latin_name"]["text"]))
        self.assertEqual("", record["product"]["cultivar_guess"])

    def test_a_page_with_a_product_keeps_it_even_beside_a_group(self):
        page = ('<script type="application/ld+json">{"@type": "Product", "name": "Plain"}</script>'
                '<script type="application/ld+json">{"@type": "ProductGroup", "name": "Group", '
                '"hasVariant": [{"@type": "Product", "sku": "V1", "offers": {"price": "1.00"}}]}</script>')
        self.assertEqual(["Plain"], [product["name"] for product in seedpage.json_ld_products(page)])


class EtsyShopTest(unittest.TestCase):
    """#436: an Etsy listing (Palm Beach Seed Company, read in a browser 2026-12-20): the shop is the vendor."""

    URL = "https://www.etsy.com/listing/832508819/good-king-henry-seeds-chenopodium-bonus"

    def setUp(self):
        with open(os.path.join(SAMPLES, "etsy-com-good-king-henry-seeds-chenopodium-bonus.html"), encoding="utf-8") as page:
            self.record = seedpage.parse_page(page.read(), self.URL)

    def test_the_shop_is_the_vendor(self):
        self.assertEqual(("Palm Beach Seed Company", "https://www.etsy.com/shop/PalmBeachSeedCompany"),
                         (self.record["vendor"]["name"], self.record["vendor"]["website"]))

    def test_the_latin_name_in_the_product_name(self):
        self.assertEqual("Chenopodium bonus-henricus", self.record["facts"]["latin_name"]["text"])

    def test_seed_count_and_price(self):
        offer = self.record["offers"][0]
        self.assertEqual((30, 11.99, "832508819"), (offer["seed_count"], offer["price_usd"], offer["sku"]))
