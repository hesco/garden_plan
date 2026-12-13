"""Every schema migration ships with its revert, and the tests take every version down and up again
(docs/CONTRIBUTING.md, "Changing the database schema"; the maintainer, 2026-12-12). In-memory databases only."""
import os
import sqlite3
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import dataops, db, schema                    # noqa: E402
from garden.db import GardenError                         # noqa: E402

FIRST_VERSION = 1


def shape(connection):
    """{table: sorted column names}: what a schema version looks like, whatever order its columns were added in."""
    tables = [row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    return {table: sorted(row[1] for row in connection.execute("PRAGMA table_info(%s)" % table)) for table in tables}


class MigrationsTest(unittest.TestCase):
    def fresh(self):
        connection = sqlite3.connect(":memory:")
        self.addCleanup(connection.close)
        db.create_fresh(connection)
        return connection

    def test_every_migration_has_a_revert(self):
        self.assertEqual(sorted(schema.REVERTS), sorted(schema.MIGRATIONS))
        for version in schema.MIGRATIONS:
            self.assertTrue(schema.MIGRATIONS[version], "v%d has no migration" % version)
            self.assertTrue(schema.REVERTS[version], "v%d has no revert" % version)

    def test_each_version_reverts_and_migrates_back_to_the_same_schema(self):
        current = self.fresh()
        expected = {version: None for version in range(FIRST_VERSION, schema.SCHEMA_VERSION + 1)}
        expected[schema.SCHEMA_VERSION] = shape(current)
        for version in range(schema.SCHEMA_VERSION - 1, FIRST_VERSION - 1, -1):   # down, one version at a time
            self.assertEqual(dataops.revert(current, version), [version + 1])
            self.assertEqual(db.user_version(current), version)
            expected[version] = shape(current)
            self.assertNotEqual(expected[version], expected[version + 1], "reverting v%d changed nothing" % (version + 1))
        for version in range(FIRST_VERSION + 1, schema.SCHEMA_VERSION + 1):     # and up again
            self.assertEqual(dataops.migrate(current, target=version), [version])
            self.assertEqual(shape(current), expected[version], "v%d after down and up" % version)

    def test_a_revert_keeps_the_data_the_older_version_has(self):
        connection = self.fresh()
        connection.execute("INSERT INTO varieties (ord, variety) VALUES (10, 'Kale')")
        connection.execute("INSERT INTO seed_costs (ord, variety, vendor) VALUES (10, 'Kale', 'Baker Creek')")
        connection.execute("INSERT INTO journal (recorded_at, id, entry_type) VALUES ('2026-12-12', 'x', 'water')")
        connection.commit()

        dataops.migrate(connection, target=FIRST_VERSION)
        self.assertEqual(connection.execute("SELECT variety, vendor FROM seed_costs").fetchall(), [("Kale", "Baker Creek")])
        self.assertNotIn("journal", shape(connection))                         # what v4 added is gone, data and all

        dataops.migrate(connection)
        self.assertEqual(connection.execute("SELECT variety FROM varieties").fetchall(), [("Kale",)])
        self.assertEqual(connection.execute("SELECT COUNT(*) FROM journal").fetchone()[0], 0)

    def test_a_missing_revert_says_so(self):
        connection = self.fresh()
        with self.assertRaises(GardenError) as caught:
            dataops.revert(connection, schema.SCHEMA_VERSION - 1, reverts={})
        self.assertIn("No revert from schema v%d" % schema.SCHEMA_VERSION, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
