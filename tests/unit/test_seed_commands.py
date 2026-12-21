"""#145: `garden seed fetch`, `apply` and `add` keep their logic in functions any client can call: seed_fetch.fetch
reports progress through a callback (silent by default) instead of printing, and seed_apply.apply_record_files returns
what it did. The parsing and the database work underneath are test_seed's; here, only what these functions add."""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import seed, seed_apply, seed_fetch            # noqa: E402


class FetchTest(unittest.TestCase):
    def test_nothing_to_read_reads_nothing(self):
        with mock.patch.object(seed, "fetch_records") as fetch_records:
            self.assertEqual(seed_fetch.fetch([], "/records"), [])
        fetch_records.assert_not_called()

    def test_progress_goes_to_the_callback_and_is_silent_without_one(self):
        def fake_fetch(urls, out_folder, pause_seconds, say, **options):
            say("reading " + urls[0])
            return [os.path.join(out_folder, "record.json")]

        heard = []
        with mock.patch.object(seed, "fetch_records", side_effect=fake_fetch):
            paths = seed_fetch.fetch(["https://example.com/kale"], "/records", progress=heard.append,
                                     vendor_domains={"example.com"})
            silent = seed_fetch.fetch(["https://example.com/kale"], "/records", vendor_domains={"example.com"})

        self.assertEqual(paths, ["/records/record.json"])
        self.assertEqual(heard, ["reading https://example.com/kale"])
        self.assertEqual(silent, ["/records/record.json"])


class KnownVendorsTest(unittest.TestCase):
    """#442: garden downloads only from the garden's seed vendors, unless told a site is a new vendor."""

    KNOWN = {"rareseeds.com", "shop.seedsavers.org", "etsy.com"}

    def test_known_sites_with_or_without_www_and_subdomains(self):
        self.assertEqual([], seed.unknown_vendor_urls(["https://www.rareseeds.com/products/kale",
                                                       "https://rareseeds.com/x",
                                                       "https://shop.seedsavers.org/mizuna",
                                                       "https://www.etsy.com/listing/1/x"], self.KNOWN))

    def test_other_sites_are_unknown_even_if_they_contain_a_vendors_name(self):
        unknown = ["https://example.com/kale", "https://rareseeds.com.evil.example/x", "https://notrareseeds.com/",
                   "http://127.0.0.1:8765/api/v1/doctor", "file:///etc/passwd"]
        self.assertEqual(unknown, seed.unknown_vendor_urls(unknown, self.KNOWN))

    def test_an_unknown_site_downloads_nothing_and_says_how_to_add_it(self):
        with mock.patch.object(seed, "fetch_records") as fetch_records:
            with self.assertRaises(seed_fetch.GardenError) as refused:
                seed_fetch.fetch(["https://example.com/kale"], "/records", vendor_domains=self.KNOWN)
        fetch_records.assert_not_called()
        self.assertIn("example.com is not among your seed vendors", str(refused.exception))
        self.assertIn("garden seed fetch --new-vendor https://example.com/kale", str(refused.exception))

    def test_new_vendor_reads_it(self):
        with mock.patch.object(seed, "fetch_records", return_value=["/records/r.json"]) as fetch_records:
            paths = seed_fetch.fetch(["https://example.com/kale"], "/records", vendor_domains=self.KNOWN,
                                     new_vendor=True)
        self.assertEqual(["/records/r.json"], paths)
        fetch_records.assert_called_once()

    def test_no_vendors_given_means_none_known(self):
        with mock.patch.object(seed, "fetch_records") as fetch_records:
            with self.assertRaises(seed_fetch.GardenError):
                seed_fetch.fetch(["https://rareseeds.com/kale"], "/records")
        fetch_records.assert_not_called()


class ApplyTest(unittest.TestCase):
    def test_returns_the_report_the_variety_and_whether_the_plan_was_recalculated(self):
        report = seed.ApplyReport(variety="Kale 'Dwarf Siberian'", is_new_variety=True)
        with mock.patch.object(seed, "read_record", return_value={}), \
                mock.patch.object(seed_apply.db, "connect"), \
                mock.patch.object(seed_apply.paths, "crop_reference", return_value="crops.json"), \
                mock.patch.object(seed, "apply_records", return_value=report) as apply_records, \
                mock.patch.object(seed_apply.model, "refresh_unless_no_plan", return_value="no plan yet"):
            applied = seed_apply.apply_record_files("/garden/data", ["one.json"], name="Kale 'Dwarf Siberian'")

        self.assertEqual(applied,
                         {"report": report, "variety": "Kale 'Dwarf Siberian'", "not_refreshed": "no plan yet"})
        self.assertEqual(apply_records.call_args.kwargs["name"], "Kale 'Dwarf Siberian'")


if __name__ == "__main__":
    unittest.main()
