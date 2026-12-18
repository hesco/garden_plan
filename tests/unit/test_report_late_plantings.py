"""#289: Appendix D marks late plantings, red when very late, and the cover says how many."""
import datetime
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import lateness      # noqa: E402
from garden.report import content      # noqa: E402

TODAY = datetime.date(2026, 12, 18)


def late(grade, days_late=20):
    return lateness.Lateness("Spinach (variety TBD)", "spinach|FFF26|-45|direct", "direct sow", TODAY, days_late, 45,
                             grade, datetime.date(2027, 9, 7))


class RowClassTest(unittest.TestCase):

    def test_a_pair_mismatch_first_then_late_then_enabled(self):
        enabled = {"enabled": True}

        self.assertEqual(content.planting_row_class(enabled, True, late(lateness.VERY_LATE)), "warning")
        self.assertEqual(content.planting_row_class(enabled, False, late(lateness.VERY_LATE)), "very-late")
        self.assertEqual(content.planting_row_class(enabled, False, late(lateness.LATE)), "late")
        self.assertEqual(content.planting_row_class(enabled, False, None), "enabled")
        self.assertEqual(content.planting_row_class({"enabled": False}, False, None), "disabled")


class CoverWarningTest(unittest.TestCase):

    def test_the_cover_says_how_many_are_late(self):
        plan = types.SimpleNamespace(rows=[{"pair_check": "ok"}], late=[late(lateness.VERY_LATE), late(lateness.LATE, 3)])

        warnings = content.cover_warnings(plan)

        self.assertEqual(len(warnings), 1)
        self.assertTrue(warnings[0].startswith("Heads-up: 2 planting steps past their date (1 very late)"))

    def test_nothing_late_nothing_said(self):
        plan = types.SimpleNamespace(rows=[{"pair_check": "ok"}], late=[])
        self.assertEqual(content.cover_warnings(plan), [])


if __name__ == "__main__":
    unittest.main()
