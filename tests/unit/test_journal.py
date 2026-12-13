"""#154: garden/journal.py, the garden log's model: entry types, recording, append-only corrections, totals, merging.
An in-memory database of the current schema; nothing on disk."""
import os
import sqlite3
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import db, journal, schema                   # noqa: E402
from garden.db import GardenError                         # noqa: E402


_OPENED = []


def fresh_database():
    connection = sqlite3.connect(":memory:")
    db.create_fresh(connection)
    _OPENED.append(connection)
    return connection


def tearDownModule():
    for connection in _OPENED:
        connection.close()


class EntryTypesTest(unittest.TestCase):
    def test_every_action_the_maintainer_chose_is_an_entry_type(self):
        chosen = ["purchase", "soil-temp", "seed-start", "direct-sow", "plant-out", "feed", "water", "harvest",
                  "germinate", "thin", "pot-up", "harden-off", "fail", "amend", "mulch", "prune", "cover", "uncover",
                  "pest", "weed", "air-temp", "rain", "soil-test", "sun", "use", "save-seed", "move", "note"]
        self.assertEqual(sorted(chosen), sorted(journal.ENTRY_TYPES))

    def test_each_type_knows_the_tables_it_fills(self):
        self.assertEqual(journal.ENTRY_TYPES["water"].tables(), [])
        self.assertEqual(journal.ENTRY_TYPES["germinate"].tables(), ["journal_counts"])
        self.assertEqual(journal.ENTRY_TYPES["purchase"].tables(), ["journal_purchases", "journal_seed_lots"])
        for kind in journal.ENTRY_TYPES.values():
            for table in kind.tables():
                self.assertIn(table, schema.RELATED_COLS)

    def test_missing_details_name_what_to_ask(self):
        missing = dict(journal.missing_details("harvest", {}))
        self.assertEqual(sorted(missing), ["planting", "quantity", "unit"])     # planting: "planting or variety"
        self.assertEqual(journal.missing_details("harvest", {"variety": "Kale", "quantity": 1, "unit": "lb"}), [])
        self.assertEqual(journal.missing_details("water", {}), [])

    def test_an_unknown_type_is_refused_with_the_list(self):
        with self.assertRaises(GardenError) as caught:
            journal.entry_type("harvset")
        self.assertIn("harvest", str(caught.exception))


class UnitsTest(unittest.TestCase):
    def test_weights_in_grams_counts_kept_as_counts(self):
        self.assertEqual(journal.in_grams(1, "lb"), 453.592)
        self.assertEqual(journal.in_grams(6, "ounces"), 170.097)
        self.assertEqual(journal.in_grams(250, "g"), 250.0)
        self.assertIsNone(journal.in_grams(3, "heads"))
        self.assertIsNone(journal.in_grams(None, "lb"))
        self.assertEqual(journal.unit_name("Lbs"), "lb")


class RecordTest(unittest.TestCase):
    def setUp(self):
        self.connection = fresh_database()
        for order, variety in enumerate(["Kale", "Chard"], 1):
            self.connection.execute("INSERT INTO varieties (ord, variety) VALUES (?, ?)", (order, variety))

    def test_an_unknown_variety_is_kept_with_a_warning(self):
        entry = journal.record(self.connection, "harvest", {"variety": "Kael", "quantity": 1, "unit": "lb"})
        self.assertEqual(len(entry["warnings"]), 1)
        self.assertIn("'Kael' isn't a variety in this garden", entry["warnings"][0])
        self.assertEqual(self.connection.execute("SELECT variety FROM journal").fetchone(), ("Kael",))

    def test_a_harvest_is_one_journal_row_with_its_weight(self):
        entry = journal.record(self.connection, "harvest", {"variety": "Kale", "quantity": "1.5", "unit": "lb"},
                               happened_on="2026-12-12", recorded_by="Hugh")
        self.assertEqual(entry["warnings"], [])
        row = self.connection.execute("SELECT entry_type, variety, quantity, unit, quantity_g, recorded_by FROM journal").fetchall()
        self.assertEqual(row, [("harvest", "Kale", 1.5, "lb", 680.389, "Hugh")])

    def test_a_missing_detail_is_a_warning_and_the_entry_is_kept(self):
        entry = journal.record(self.connection, "harvest", {"variety": "Chard"})
        self.assertEqual(len(entry["warnings"]), 2)
        self.assertEqual(self.connection.execute("SELECT COUNT(*) FROM journal").fetchone()[0], 1)

    def test_related_rows_link_to_their_entry(self):
        entry = journal.record(self.connection, "purchase", {"item": "seed", "vendor": "Baker Creek", "cost": "4.25",
                                                            "variety": "Tomato", "quantity": 1, "unit": "each"})
        purchase = self.connection.execute("SELECT journal_id, vendor, cost_usd FROM journal_purchases").fetchall()
        lot = self.connection.execute("SELECT journal_id, variety, origin FROM journal_seed_lots").fetchall()
        self.assertEqual(purchase, [(entry["id"], "Baker Creek", 4.25)])
        self.assertEqual(lot, [(entry["id"], "Tomato", "bought")])

    def test_purchases_are_more_than_seed_and_add_up_by_category(self):
        journal.record(self.connection, "purchase", {"item": "15 gal grow bags", "category": "containers",
                                                    "quantity": 4, "unit": "each", "cost": "23.96", "vendor": "Lowe's"})
        journal.record(self.connection, "purchase", {"item": "seed packet", "variety": "Tomato", "cost": "4.25"})
        categories = self.connection.execute("SELECT category FROM journal_purchases ORDER BY category").fetchall()
        self.assertEqual(categories, [("containers",), ("seed",)])          # a variety makes it seed
        self.assertEqual(self.connection.execute("SELECT COUNT(*) FROM journal_seed_lots").fetchone()[0], 1)
        spent = {total["key"]: total["cost_usd"] for total in journal.spending_totals(self.connection)}
        self.assertEqual(spent, {"containers": 23.96, "seed": 4.25})
        by_vendor = [total["key"] for total in journal.spending_totals(self.connection, by="vendor")]
        self.assertEqual(by_vendor, ["(none)", "Lowe's"])

    def test_a_soil_test_is_one_reading_row_per_measure(self):
        journal.record(self.connection, "soil-test", {"space": "bed 1", "ph": "6.4", "nitrogen": "20"})
        readings = sorted(self.connection.execute("SELECT measure, reading, unit FROM journal_readings").fetchall())
        self.assertEqual(readings, [("nitrogen", 20, "ppm"), ("ph", 6.4, "pH")])

    def test_a_correction_replaces_and_a_retraction_withdraws(self):
        first = journal.record(self.connection, "harvest", {"variety": "Kale", "quantity": 1, "unit": "lb"})
        journal.record(self.connection, "harvest", {"variety": "Kale", "quantity": 2, "unit": "lb"},
                       supersedes=first["id"])
        other = journal.record(self.connection, "harvest", {"variety": "Chard", "quantity": 1, "unit": "lb"})
        journal.retract(self.connection, other["id"])

        current = journal.entries(self.connection)
        self.assertEqual([(entry["variety"], entry["quantity"]) for entry in current], [("Kale", 2)])
        self.assertEqual(len(journal.entries(self.connection, include_superseded=True)), 4)   # nothing deleted
        self.assertEqual(journal.harvest_totals(self.connection)[0]["pounds"], 2.0)

    def test_totals_by_variety_species_and_season(self):
        for variety, quantity, unit, day in (("Kale 'Red Russian'", 8, "oz", "2026-12-01"),
                                             ("Kale 'Dwarf Siberian'", 1, "lb", "2027-01-02"),
                                             ("Lettuce", 3, "heads", "2027-01-03")):
            journal.record(self.connection, "harvest", {"variety": variety, "quantity": quantity, "unit": unit},
                           happened_on=day)
        by_species = {total["key"]: total for total in journal.harvest_totals(self.connection, by="species")}
        self.assertEqual(by_species["Kale"]["pounds"], 1.5)
        self.assertEqual(by_species["Lettuce"]["counts"], {"heads": 3})
        by_season = [total["key"] for total in journal.harvest_totals(self.connection, by="season")]
        self.assertEqual(by_season, ["2026", "2027"])


class TranscribeTest(unittest.TestCase):
    def test_a_spreadsheet_of_notes_comes_in_once_each_on_its_own_date(self):
        import tempfile
        connection = fresh_database()
        connection.execute("INSERT INTO varieties (ord, variety) VALUES (1, 'Kale')")
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as sheet:
            sheet.write("date,type,variety,quantity,unit,note\n2026-05-02,harvest,Kale,6,oz,first cut\n"
                        "2026-05-03,wtaer,,,,oops\n")
        self.addCleanup(os.remove, sheet.name)
        first = journal.import_csv(connection, sheet.name)
        again = journal.import_csv(connection, sheet.name)
        self.assertEqual((first["added"], first["skipped"], again["added"], again["skipped"]), (1, 0, 0, 1))
        self.assertIn("no entry type 'wtaer'", first["warnings"][0])
        entry = journal.entries(connection)[0]
        self.assertEqual((entry["happened_on"], entry["quantity_g"], entry["note"]), ("2026-05-02", 170.097, "first cut"))

    def test_the_columns_for_a_type(self):
        self.assertEqual(journal.csv_columns("harvest"), ["date", "planting", "variety", "quantity", "unit", "note", "by"])
        self.assertEqual(journal.csv_columns()[:2], ["date", "type"])


class MergeTest(unittest.TestCase):
    def test_importing_twice_adds_nothing_the_second_time(self):
        phone, laptop = fresh_database(), fresh_database()
        journal.record(phone, "germinate", {"variety": "Tomato", "sown": 24, "up": 18}, source="phone")
        exported = journal.export_entries(phone)

        self.assertEqual(journal.import_entries(laptop, exported), {"added": 1, "skipped": 0})
        self.assertEqual(journal.import_entries(laptop, exported), {"added": 0, "skipped": 1})
        merged = journal.entries(laptop)
        self.assertEqual(merged[0]["source"], "phone")
        self.assertEqual(merged[0]["related"]["journal_counts"][0]["up"], 18)

    def test_something_else_is_refused(self):
        with self.assertRaises(GardenError):
            journal.import_entries(fresh_database(), {"entries": []})


class SchemaTest(unittest.TestCase):
    def test_a_v3_database_migrates_to_the_journal(self):
        from garden import dataops
        connection = fresh_database()
        for table in ["journal"] + list(schema.RELATED_COLS) + ["system_codes", "user_codes"]:
            connection.execute("DROP TABLE %s" % table)
        connection.execute("PRAGMA user_version = 3")
        self.assertEqual(dataops.migrate(connection)[0], 4)          # and on to the current version
        journal.record(connection, "water", {})
        self.assertEqual(connection.execute("SELECT COUNT(*) FROM journal").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
