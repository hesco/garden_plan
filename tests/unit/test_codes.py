"""#229: garden/codes.py, short codes for varieties and plantings: given once, never reused; s (shipped) before
u (yours); a code read as the kind the command wants. An in-memory database; nothing on disk."""
import os
import sqlite3
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import codes, db                              # noqa: E402
from garden.db import GardenError                         # noqa: E402


class CodesTest(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.addCleanup(self.connection.close)
        db.create_fresh(self.connection)
        for order, variety in enumerate(["Kale (variety TBD)", "Good King Henry"], 1):
            self.connection.execute("INSERT INTO varieties (ord, variety) VALUES (?, ?)", (order, variety))
        self.connection.execute("INSERT INTO planting_templates (ord, crop, species_variety, planting_id) "
                                "VALUES (1, 'Kale (variety TBD)', 'Kale (variety TBD) — starts', 'kale|NOW26|0|transplant')")
        codes.ensure(self.connection, "s")            # what garden ships

    def add_variety(self, name):
        self.connection.execute("INSERT INTO varieties (ord, variety) VALUES (99, ?)", (name,))

    def test_shipped_things_get_system_codes_and_yours_get_user_codes(self):
        self.add_variety("Kale 'Lacinato'")
        given = codes.ensure(self.connection)
        self.assertEqual(given, [{"code": "u0001", "kind": "variety", "name": "Kale 'Lacinato'"}])
        by_name = codes.codes_by_name(self.connection, "variety")
        self.assertEqual(by_name, {"Good King Henry": "s0001", "Kale (variety TBD)": "s0002", "Kale 'Lacinato'": "u0001"})
        self.assertEqual(codes.codes_by_name(self.connection, "planting"), {"kale|NOW26|0|transplant": "s0001"})

    def test_a_code_is_never_given_twice(self):
        self.add_variety("Kale 'Lacinato'")
        codes.ensure(self.connection)
        self.connection.execute("DELETE FROM varieties WHERE variety = ?", ("Kale 'Lacinato'",))
        self.add_variety("Arugula 'Wild Rocket'")                  # first by name, but codes go on from the highest
        codes.ensure(self.connection)
        self.assertEqual(codes.resolve(self.connection, "variety", "u2"), "Arugula 'Wild Rocket'")
        self.assertEqual(codes.resolve(self.connection, "variety", "u1"), "Kale 'Lacinato'")   # still its own

    def test_the_command_decides_the_kind(self):
        self.assertEqual(codes.resolve(self.connection, "variety", "s1"), "Good King Henry")
        self.assertEqual(codes.resolve(self.connection, "planting", "s1"), "kale|NOW26|0|transplant")

    def test_names_pass_through_and_bare_numbers_work_when_unambiguous(self):
        self.assertEqual(codes.resolve(self.connection, "variety", "Good King Henry"), "Good King Henry")
        self.assertEqual(codes.resolve(self.connection, "variety", "2"), "Kale (variety TBD)")
        self.add_variety("Kale 'Lacinato'")
        codes.ensure(self.connection)
        with self.assertRaises(GardenError) as caught:                     # s1 and u1 both exist now
            codes.resolve(self.connection, "variety", "1")
        self.assertIn("s0001 Good King Henry", str(caught.exception))
        self.assertIn("u0001 Kale 'Lacinato'", str(caught.exception))

    def test_an_unknown_code_points_to_find(self):
        with self.assertRaises(GardenError) as caught:
            codes.resolve(self.connection, "variety", "s77")
        self.assertIn("garden find", str(caught.exception))

    def test_search_by_a_few_letters_and_by_a_plantings_variety(self):
        found = codes.search(self.connection, "hen")
        self.assertEqual([(match["code"], match["name"]) for match in found], [("s0001", "Good King Henry")])
        plantings = codes.search(self.connection, "kale", "planting")
        self.assertEqual(plantings[0]["name"], "kale|NOW26|0|transplant")
        self.assertEqual(codes.search(self.connection, "s1", "planting")[0]["code"], "s0001")

    def test_a_renamed_variety_keeps_its_code(self):
        codes.rename(self.connection, "variety", "Good King Henry", "Good King Henry 'Royal'")
        self.assertEqual(codes.resolve(self.connection, "variety", "s1"), "Good King Henry 'Royal'")


    def test_codes_are_written_with_four_digits_and_typed_without(self):
        """@hesco, 2026-12-12 (#229 Q5): padded, so they sort as text; the zeros are optional when typed."""
        self.assertEqual(codes.code_text("s", 28), "s0028")
        for typed in ("s28", "S28", "s0028", " s028 ", "28", "0028"):
            self.assertTrue(codes.is_code(typed), typed)
        self.assertEqual(codes.cleaned("S28 "), "s0028")
        self.assertEqual(codes.cleaned("Kale 'Lacinato'"), "Kale 'Lacinato'")
        self.assertEqual(sorted(["s0028", "s0003", "s0195"]), ["s0003", "s0028", "s0195"])
        for typed in ("s1", "S0001", "s01"):
            self.assertEqual(codes.resolve(self.connection, "planting", typed), "kale|NOW26|0|transplant")


if __name__ == "__main__":
    unittest.main()
