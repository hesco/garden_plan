"""#290: a page saved from a browser knows its address: --url, the one URL given beside --html, or the page's own
"saved from url=" line; and a vendor already known by name is matched, with a warning, instead of crashing."""
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from garden import seed, seed_fetch, seedpage  # noqa: E402
from garden.db import GardenError  # noqa: E402

PAGE_URL = "https://shop.seedsavers.org/amish-organic-melon"
SAVED_PAGE = ("<!DOCTYPE html>\n<!-- saved from url=(0047)%s -->\n<html><head><title>Amish Melon</title></head>"
              "<body></body></html>" % PAGE_URL)


class SavedFromTest(unittest.TestCase):
    def test_reads_the_line_browsers_write(self):
        self.assertEqual(seedpage.saved_from_url(SAVED_PAGE), PAGE_URL)

    def test_none_without_it(self):
        self.assertIsNone(seedpage.saved_from_url("<html><body>no comment here</body></html>"))


class SavedPageAddressTest(unittest.TestCase):
    def setUp(self):
        handle, self.page = tempfile.mkstemp(suffix=".html")
        with os.fdopen(handle, "w", encoding="utf-8") as page_file:
            page_file.write(SAVED_PAGE)
        self.said = []

    def tearDown(self):
        os.remove(self.page)

    def address(self, url_option, urls):
        return seed_fetch.saved_page_address(self.page, url_option, urls, self.said.append)

    def test_url_option_wins(self):
        self.assertEqual(self.address(PAGE_URL, []), (PAGE_URL, []))

    def test_the_one_url_given_beside_html_is_its_address_not_a_download(self):
        self.assertEqual(self.address(None, [PAGE_URL]), (PAGE_URL, []))
        self.assertIn("not downloading it", self.said[0])

    def test_same_url_twice_is_fine(self):
        self.assertEqual(self.address(PAGE_URL, [PAGE_URL]), (PAGE_URL, []))

    def test_otherwise_the_page_says(self):
        self.assertEqual(self.address(None, []), (PAGE_URL, []))

    def test_two_addresses_are_an_error_naming_both(self):
        with self.assertRaises(GardenError) as raised:
            self.address(PAGE_URL, ["https://other.example/x"])
        self.assertIn("https://other.example/x", str(raised.exception))
        self.assertIn(PAGE_URL, str(raised.exception))


class VendorByNameTest(unittest.TestCase):
    def test_known_name_unknown_domain_is_matched_with_a_warning(self):
        connection = sqlite3.connect(":memory:")
        connection.execute("CREATE TABLE seed_vendors (vendor TEXT UNIQUE, website, domain, shipping_or_location, "
                           "notes, first_recorded)")
        connection.execute("INSERT INTO seed_vendors VALUES ('Seed Savers Exchange', 'https://shop.seedsavers.org', "
                           "'shop.seedsavers.org', NULL, NULL, '2026-12-08')")
        record = {"vendor": {"name": "Seed Savers Exchange", "website": "https://unknown.invalid",
                             "domain": "unknown.invalid"}, "retrieved": "2026-12-17"}
        warnings = []

        self.assertEqual(seed.ensure_vendor(connection, record, warn=warnings.append), "Seed Savers Exchange")
        self.assertIn("Matched by name", warnings[0])
        self.assertEqual(connection.execute("SELECT COUNT(*) FROM seed_vendors").fetchone()[0], 1)


class MissingSavedPageTest(unittest.TestCase):
    """A missing --html file is a clear error, not a traceback (@hesco, 2026-12-17, in a try shell)."""

    def test_a_missing_file_is_named(self):
        with self.assertRaisesRegex(GardenError, "--html /nowhere/page.html: no such file"):
            seed_fetch.saved_page_address("/nowhere/page.html", None, [], lambda line: None)

    def test_in_a_try_shell_it_says_why(self):
        with mock.patch.dict(os.environ, {"HOME": "/tmp/garden-try-298-abc/home"}):
            with self.assertRaisesRegex(GardenError, "try's own home"):
                seed_fetch.saved_page_address("~/Downloads/page.html", None, [], lambda line: None)


if __name__ == "__main__":
    unittest.main()
