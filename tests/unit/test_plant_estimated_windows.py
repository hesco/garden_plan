"""#292: a crop with no planting templates gets windows estimated from its values, never a refusal."""
import os
import sqlite3
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from garden import plant  # noqa: E402


def scratch_database(varieties):
    """An in-memory database with just the columns estimated_windows reads."""
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE varieties (variety TEXT, cold_hardy_to_F, indoor_lead_days, days_to_harvest, "
                       "date_confidence TEXT)")
    connection.execute("CREATE TABLE planting_templates (ord, crop TEXT, anchor TEXT, start_method TEXT)")
    connection.execute("CREATE TABLE settings (a TEXT)")
    connection.execute("INSERT INTO planting_templates VALUES (10, 'Kale (variety TBD)', 'LSF27', 'direct')")

    for row in varieties:
        connection.execute("INSERT INTO varieties VALUES (?, ?, ?, ?, NULL)", row)

    return connection


class EstimatedPlanTest(unittest.TestCase):
    def test_frost_tender_goes_out_after_the_last_frost(self):
        plan = plant.estimated_plan({"cold_hardy_to_F": 32, "indoor_lead_days": 21, "days_to_harvest": 85})

        self.assertEqual([(prefix, offset, method) for prefix, offset, method, _why in plan],
                         [("LSF", 14, "transplant")])

    def test_unknown_hardiness_counts_as_tender(self):
        plan = plant.estimated_plan({"cold_hardy_to_F": "n/a", "indoor_lead_days": None, "days_to_harvest": None})

        self.assertEqual([(prefix, offset, method) for prefix, offset, method, _why in plan], [("LSF", 14, "direct")])

    def test_frost_hardy_gets_spring_and_fall(self):
        plan = plant.estimated_plan({"cold_hardy_to_F": 20, "indoor_lead_days": None, "days_to_harvest": 50})

        self.assertEqual([(prefix, offset, method) for prefix, offset, method, _why in plan],
                         [("LSF", -28, "direct"), ("FFF", -71, "direct")])


class EstimatedWindowsTest(unittest.TestCase):
    def test_windows_fall_back_to_estimates_marked_as_such(self):
        connection = scratch_database([("Okra 'Clemson'", 32, None, 60)])

        windows = plant.windows(connection, "Okra 'Clemson'")

        self.assertEqual(list(windows), [("LSF27", "direct")])
        rows = windows[("LSF27", "direct")]
        self.assertTrue(plant.is_estimated(rows))
        self.assertIn("ESTIMATED window (#292)", rows[0]["notes"])
        self.assertEqual(rows[0]["planting_id"], "okraclemson|LSF27|14|direct")

    def test_transplant_window_has_both_rows(self):
        connection = scratch_database([("Melon 'Test'", 32, 21, 85)])

        rows = plant.windows(connection, "Melon 'Test'")[("LSF27", "transplant")]

        self.assertEqual([row["row_type"] for row in rows], ["start indoors", "transplant"])
        self.assertEqual(rows[0]["indoor_lead_days_override"], 21)

    def test_anchors_follow_the_plan_year(self):
        connection = scratch_database([("Okra 'Clemson'", 32, None, 60)])

        self.assertEqual(list(plant.windows(connection, "Okra 'Clemson'", delta=1)), [("LSF28", "direct")])

    def test_resolve_no_longer_refuses(self):
        connection = scratch_database([("Okra 'Clemson'", 32, None, 60)])

        crop, how = plant.resolve(connection, "Okra 'Clemson'", ref_json=os.devnull)

        self.assertEqual((crop, how), ("Okra 'Clemson'", plant.ESTIMATED_HOW))


if __name__ == "__main__":
    unittest.main()
