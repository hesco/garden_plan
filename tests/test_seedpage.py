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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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


if __name__ == "__main__":
    unittest.main()
