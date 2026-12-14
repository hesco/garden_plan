"""#28 and #41: garden crops list, show, set (with provenance), alias; provenance of the generic crop profiles."""
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import codes, cli, crops, db, seed                     # noqa: E402
from test_data import run, ODS                              # noqa: E402

KALE = "Kale (variety TBD)"


class CropsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.mkdtemp(prefix="garden-crops-base-")
        code, _, error = run("--data-dir", os.path.join(cls.base, "data"), "data", "import-ods", ODS, "-y", "-q")
        assert code == 0, error

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="garden-crops-")
        self.data = os.path.join(self.tmp, "data")
        shutil.copytree(os.path.join(self.base, "data"), self.data)
        self.connection = db.connect(self.data)

    def tearDown(self):
        self.connection.close()
        shutil.rmtree(self.tmp)

    def garden(self, *arguments):
        return run("--data-dir", self.data, *arguments)

    def test_list_counts_provenance_and_filters(self):
        everything = crops.list_varieties(self.connection)
        self.assertEqual(len(everything), self.connection.execute("SELECT COUNT(*) FROM varieties").fetchone()[0])
        kale = next(item for item in everything if item["variety"] == KALE)
        self.assertGreater(kale["estimated"], 0)
        enabled = crops.list_varieties(self.connection, enabled_only=True)
        self.assertTrue(enabled and all(item["enabled"] for item in enabled))
        self.assertLess(len(enabled), len(everything))

    def test_a_short_code_stands_for_its_variety(self):
        """#229, with #238: the list gives each variety's code, and show and set take one in place of the name."""
        codes.ensure(self.connection)
        kale_code = codes.codes_by_name(self.connection, "variety")[KALE]

        listed = {item["variety"]: item["code"] for item in crops.list_varieties(self.connection)}
        self.assertEqual(listed[KALE], kale_code)
        self.assertEqual(crops.resolve_variety(self.connection, kale_code), KALE)
        self.assertEqual(crops.resolve_variety(self.connection, kale_code.upper()), KALE)
        self.assertEqual(crops.show_variety(self.connection, kale_code)["variety"], KALE)
        self.assertEqual(crops.set_value(self.connection, kale_code, "days_to_harvest", "57")["variety"], KALE)

    def test_show_finds_a_variety_by_any_of_its_words(self):
        """@hesco, 2026-12-13: un-anchored, any case, any order; "should not have to remember whether henry was good
        or old to find the king"."""
        dwarf_siberian = "Kale 'Dwarf Siberian'"
        for typed in ("dwarf siberian", "SIBERIAN", "sib kale", "Kale 'Dwarf"):
            self.assertEqual(crops.resolve_variety(self.connection, typed), dwarf_siberian, typed)

        codes.ensure(self.connection)
        with self.assertRaisesRegex(Exception, "matches [0-9]+ varieties; give the code of the one you mean:\n  [su][0-9]{4} "):
            crops.resolve_variety(self.connection, "kale")
        with self.assertRaisesRegex(Exception, "no variety 'zzz'"):
            crops.resolve_variety(self.connection, "zzz")

    def test_a_word_matches_from_its_start(self):
        self.assertTrue(codes.matches("Good King Henry (variety TBD)", "henry good"))
        self.assertTrue(codes.matches("Kale 'Dwarf Siberian'", "sib"))
        self.assertFalse(codes.matches("Comfrey (Bocking 14, root cuttings)", "king"))

    def test_unresearched_is_the_research_to_do_list(self):
        to_research = [item["variety"] for item in crops.list_varieties(self.connection, unresearched="days_to_harvest")]
        self.assertIn(KALE, to_research)
        crops.set_value(self.connection, KALE, "days_to_harvest", "55", source="packet")
        to_research = [item["variety"] for item in crops.list_varieties(self.connection, unresearched="days_to_harvest")]
        self.assertNotIn(KALE, to_research, "a value with a source is no longer to research")

    def test_blank_lists_only_the_empty_values(self):
        """@hesco, 2026-12-13: --missing listed estimated values that were there. --blank lists only empty ones."""
        self.assertNotIn(KALE, [item["variety"] for item in crops.list_varieties(self.connection, blank="days_to_harvest")])
        crops.set_value(self.connection, KALE, "days_to_harvest", "")
        self.assertIn(KALE, [item["variety"] for item in crops.list_varieties(self.connection, blank="days_to_harvest")])

    def test_show_gives_the_code_and_only_the_fields_asked_for(self):
        codes.ensure(self.connection)            # as garden crops show does
        shown = crops.show_variety(self.connection, KALE, fields=["days_to_harvest", "spacing_in"])
        self.assertRegex(shown["code"], "^[su][0-9]{4}$")
        self.assertEqual([field["field"] for field in shown["fields"]], ["days_to_harvest", "spacing_in"])
        with self.assertRaisesRegex(Exception, "no field 'days_to_harvst'"):
            crops.show_variety(self.connection, KALE, fields=["days_to_harvst"])

    def test_field_names_at_the_end_are_fields(self):
        self.assertEqual(crops.split_fields(self.connection, ["kale", "dwarf", "days_to_harvest", "spacing_in"]),
                         (["kale", "dwarf"], ["days_to_harvest", "spacing_in"]))
        self.assertEqual(crops.split_fields(self.connection, ["days_to_harvest"]), (["days_to_harvest"], []),
                         "a lone word is always the variety")
        with self.assertRaisesRegex(Exception, "no field 'spacing_'.*fields: "):
            crops.split_fields(self.connection, ["kale", "spacing_"])

    def test_set_records_user_provenance_like_a_workbook_edit(self):
        change = crops.set_value(self.connection, KALE, "days_to_harvest", "55", source="Johnny's packet 2026")
        self.assertEqual((change["old"] is not None, change["new"]), (True, 55))
        shown = crops.show_variety(self.connection, KALE)
        field = next(field for field in shown["fields"] if field["field"] == "days_to_harvest")
        self.assertEqual((field["value"], field["provenance"], field["source"]), (55, "user", "Johnny's packet 2026"))

        crops.set_value(self.connection, KALE, "days_to_harvest", "")
        field = next(field for field in crops.show_variety(self.connection, KALE)["fields"]
                     if field["field"] == "days_to_harvest")
        self.assertEqual((field["value"], field["provenance"]), (None, None))

    def test_set_needs_the_exact_name_and_a_real_field(self):
        with self.assertRaisesRegex(Exception, "give the name or the code of"):
            crops.set_value(self.connection, "Kale", "days_to_harvest", "50")
        with self.assertRaisesRegex(Exception, "no field"):
            crops.set_value(self.connection, KALE, "days_to_heaven", "50")
        with self.assertRaisesRegex(Exception, "seed rename"):
            crops.set_value(self.connection, KALE, "variety", "Kale 2")

    def test_set_command_saves(self):
        self.connection.close()
        code, out, error = self.garden("crops", "set", KALE, "spacing_in", "12", "--source", "UGA Extension")
        self.assertEqual(code, 0, out + error)
        code, out, error = self.garden("crops", "show", KALE, "-v")
        self.assertIn("UGA Extension", out)
        self.connection = db.connect(self.data)

    def test_generic_crop_values_carry_their_source_into_inheriting_varieties(self):
        """#41: crops set on a crop of crop_reference.json records its provenance there; a variety filled from it
        stays estimated but names that source."""
        change = crops.set_value(self.connection, "turnip", "days_to_harvest", "40", source="UGA Extension C 963",
                                 data_folder=self.data)
        self.assertTrue(change["where"].endswith("crop_reference.json"))
        with open(change["where"], encoding="utf-8") as reference_file:
            turnip = json.load(reference_file)["crops"]["turnip"]
        self.assertEqual(turnip["values"]["days_to_harvest"], 40)
        self.assertEqual(turnip["provenance"]["days_to_harvest"]["source"], "UGA Extension C 963")

        profile = seed.Profile("reference", "turnip", turnip["values"], seed.researched_sources(turnip))
        self.assertIn("UGA Extension C 963", profile.source_for("days_to_harvest"))
        self.assertIn("unverified", profile.source_for("spacing_in"))

    def test_shipped_reference_says_its_values_are_estimates(self):
        with open(os.path.join(ROOT, "data", "crops", "crop_reference.json"), encoding="utf-8") as reference_file:
            reference = json.load(reference_file)
        self.assertEqual(reference["provenance_default"]["provenance"], "estimated")

    def test_alias(self):
        added = crops.add_alias(self.connection, self.data, KALE, "Lacinato")
        self.assertEqual((added["alias"], added["target"], added["kind"]), ("lacinato", KALE, "row"))
        with self.assertRaisesRegex(Exception, "already finds"):
            crops.add_alias(self.connection, self.data, "Mustard greens (variety TBD)", "lacinato")
        moved = crops.add_alias(self.connection, self.data, "Mustard greens (variety TBD)", "lacinato", replace=True)
        self.assertEqual(moved["replaced"], KALE)
        reference = crops.add_alias(self.connection, self.data, "turnip", "tokyo market")
        self.assertEqual(reference["kind"], "reference")
        with open(reference["file"], encoding="utf-8") as reference_file:
            self.assertIn("tokyo market", json.load(reference_file)["crops"]["turnip"]["aliases"])

    def test_commands_are_built(self):
        self.assertNotIn("crops", cli.PLANNED)
        code, out, _ = self.garden("crops", "list", "--unresearched", "days_to_harvest")
        self.assertEqual(code, 0)
        self.assertIn(KALE, out)


if __name__ == "__main__":
    unittest.main()
