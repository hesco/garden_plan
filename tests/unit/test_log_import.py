"""#145: `garden log import`'s logic as a function a GUI can call: garden/log_import.import_file returns what it did,
for every kind of file, and a dry run changes nothing. An in-memory database stands in for the garden's."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import db, journal, log_import                # noqa: E402
from garden.db import GardenError                         # noqa: E402


class KeptOpen:
    """The in-memory database, handed out by db.connect; closing it is left to the test."""

    def __init__(self, connection):
        self.connection = connection

    def __getattr__(self, name):
        return getattr(self.connection, name)

    def close(self):
        self.connection.commit()


class ImportFileTest(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        db.create_fresh(self.connection)
        self.connection.execute("INSERT INTO varieties (ord, variety) VALUES (1, 'Kale')")
        self.addCleanup(self.connection.close)

        patcher = mock.patch.object(log_import.db, "connect", lambda *args, **kwargs: KeptOpen(self.connection))
        patcher.start()
        self.addCleanup(patcher.stop)

        self.folder = tempfile.mkdtemp(prefix="garden-log-import-")
        self.addCleanup(lambda: [os.remove(os.path.join(self.folder, name)) for name in os.listdir(self.folder)])

    def write(self, name, text):
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as file:
            file.write(text)
        return path

    def entry_count(self):
        return self.connection.execute("SELECT count(*) FROM journal").fetchone()[0]

    def test_a_spreadsheet_of_entries_comes_in_once(self):
        path = self.write("harvests.csv", "date,variety,quantity,unit,note\n2026-05-02,Kale,6,oz,first cut\n")

        first = log_import.import_file("/garden/data", path, "harvest", recorded_by="tester")
        again = log_import.import_file("/garden/data", path, "harvest", recorded_by="tester")

        self.assertEqual((first["layout"], first["added"], first["skipped"]), ("entries", 1, 0))
        self.assertEqual((again["added"], again["skipped"]), (0, 1))

    def test_readings_kept_by_hand_are_recognized_by_their_columns(self):
        path = self.write("soil.csv", ",".join(journal.READINGS_CSV_HEADER) + "\n2026-04-01,07:30,bed 1,4,52,F,\n")

        summary = log_import.import_file("/garden/data", path, recorded_by="tester")

        self.assertEqual((summary["layout"], summary["added"]), ("readings", 1))

    def test_an_export_from_another_device_previews_then_merges(self):
        phone = sqlite3.connect(":memory:")
        db.create_fresh(phone)
        self.addCleanup(phone.close)
        journal.record(phone, "germinate", {"variety": "Kale", "sown": 24, "up": 18}, source="phone")
        path = self.write("phone.json", json.dumps(journal.export_entries(phone)))

        preview = log_import.import_file("/garden/data", path, dry_run=True)
        self.assertEqual((preview["layout"], preview["added"], preview["skipped"]), ("export", 1, 0))
        self.assertEqual(self.entry_count(), 0)

        merged = log_import.import_file("/garden/data", path)
        self.assertEqual((merged["added"], merged["skipped"]), (1, 0))
        self.assertEqual(self.entry_count(), 1)

    def test_a_dry_run_of_a_spreadsheet_changes_nothing(self):
        path = self.write("harvests.csv", "date,variety,quantity,unit\n2026-05-02,Kale,6,oz\n")

        summary = log_import.import_file("/garden/data", path, "harvest", dry_run=True)

        self.assertEqual((summary["dry_run"], summary["added"]), (True, None))
        self.assertEqual(self.entry_count(), 0)

    def test_something_that_isnt_an_export_is_refused_even_on_a_dry_run(self):
        path = self.write("other.json", json.dumps({"entries": []}))

        with self.assertRaises(GardenError):
            log_import.import_file("/garden/data", path, dry_run=True)

    def test_a_file_that_isnt_json_is_refused_with_a_message(self):
        path = self.write("empty.json", "")

        with self.assertRaisesRegex(GardenError, "isn't a garden log export"):
            log_import.import_file("/garden/data", path)


if __name__ == "__main__":
    unittest.main()
