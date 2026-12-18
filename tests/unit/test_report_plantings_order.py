"""#277 (@hesco, 2026-12-16): Appendix D lists the plantings in ascending chronological order, by action date."""
import datetime
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden.report import content      # noqa: E402


class InDateOrderTest(unittest.TestCase):
    def test_earliest_first_and_undated_last_in_plan_order(self):
        rows = [{"name": "fall kale", "action_date": datetime.date(2027, 8, 22)},
                {"name": "no date A", "action_date": None},
                {"name": "spring peas", "action_date": datetime.date(2027, 2, 6)},
                {"name": "no date B", "action_date": None},
                {"name": "fall beets", "action_date": datetime.date(2027, 8, 22)}]
        self.assertEqual([row["name"] for row in content.in_date_order(rows)],
                         ["spring peas", "fall kale", "fall beets", "no date A", "no date B"])


if __name__ == "__main__":
    unittest.main()
