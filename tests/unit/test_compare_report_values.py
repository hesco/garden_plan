"""#126: the report's values read the same with pypdf 5 (Debian's 5.4.0) as with pypdf 6. pypdf 5 spaces out the
letters of text the page letter-spaces, so "$14.90" comes out "$ 1 4 . 9 0"; compare_report_values.py closes it up."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import compare_report_values as compare      # noqa: E402

KALE_PAGE = os.path.join(ROOT, "tests", "fixtures", "kale_page_pypdf_5.4.0.txt")

# The seven values pypdf 5.4.0 lost on @hesco's machine, 2026-12-16.
LOST_WITH_PYPDF_5 = ["$14.90", "2027-06-07", "2027-07-22", "2028-02-28", "2028-03-18", "2028-04-23", "2028-07-22"]


class LetterSpacingTest(unittest.TestCase):
    def test_a_spaced_out_line_is_closed_up(self):
        line = "R e t a i l $ 1 . 4 9 $ 1 4 . 9 0 $ 2 0 . 8 6 USDA  AMS National Retail Report"
        self.assertIn("$14.90", compare.values(line))

    def test_dates_in_a_spaced_out_row(self):
        line = ("d i s a b l e d t r a n s p l a n t  i n t o  b a g 2 0 2 8 - 0 2 - 2 8 2 0 2 8 - 0 2 - 2 8 "
                "2 0 2 8 - 0 4 - 2 3 2 0 2 8 - 0 7 - 2 2 0 0 0 . 0 M o v e")
        self.assertEqual([value for value in compare.values(line) if value.count("-") == 2],
                         ["2028-02-28", "2028-02-28", "2028-04-23", "2028-07-22"])

    def test_a_row_of_digits_stays_a_row_of_values(self):
        line = "2026-12-21 0 0 0 4 0 0 0 4 2 GAP 0.0 $0.00"
        self.assertEqual(compare.close_letter_spacing(line), line)

    def test_text_as_pypdf_6_reads_it_is_untouched(self):
        line = "Retail $1.49 $14.90 $20.86 USDA AMS National Retail Report, ads 11/21-12/3/2026"
        self.assertEqual(compare.close_letter_spacing(line), line)

    def test_the_kale_page_as_pypdf_5_read_it(self):
        with open(KALE_PAGE, encoding="utf-8") as page:
            found = set(compare.values(page.read()))
        for value in LOST_WITH_PYPDF_5:
            self.assertIn(value, found)


if __name__ == "__main__":
    unittest.main()
