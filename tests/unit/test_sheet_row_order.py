"""#329: the workbook comparison sorts rows that mix blanks, numbers and text in a column without crashing."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import sheet  # noqa: E402


class RowOrderTest(unittest.TestCase):
    def test_blanks_numbers_and_text_in_one_column(self):
        rows = [("Johnny's", "packet", 4.95), ("Johnny's", None, 4.95), ("Baker Creek", 3, None)]

        ordered = sheet.in_row_order(rows)

        self.assertEqual(ordered, [("Baker Creek", 3, None), ("Johnny's", None, 4.95), ("Johnny's", "packet", 4.95)])

    def test_the_same_rows_in_any_order_compare_equal(self):
        rows = [("a", None), ("a", "x"), ("b", 2)]

        self.assertEqual(sheet.in_row_order(rows), sheet.in_row_order(list(reversed(rows))))

    def test_a_real_difference_still_shows(self):
        self.assertNotEqual(sheet.in_row_order([("a", None)]), sheet.in_row_order([("a", "x")]))


if __name__ == "__main__":
    unittest.main()
