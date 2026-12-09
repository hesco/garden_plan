"""Formula row-shifting without LibreOffice (#13): checked against the frozen 2027 workbook."""
import os
import re
import unittest
import zipfile

from garden import odsformula

FIXTURE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures", "garden_plan_2027.ods")   # tests/fixtures/

FIRST_PLANTING_ROW = 4          # 0-based: workbook row 5
LAST_FIXED_RANGE_ROW = 242      # 0-based: workbook row 243, the end of pair_check's fixed ranges


class ShiftFormulaTest(unittest.TestCase):
    def test_relative_rows_move(self):
        self.assertEqual(odsformula.shift_formula("of:=[.A5]*[.B5]", 3), "of:=[.A8]*[.B8]")

    def test_anchored_rows_stay(self):
        formula = "of:=COUNTIF([.$J$5:.$J$243];[.J5])"
        self.assertEqual(odsformula.shift_formula(formula, 10), "of:=COUNTIF([.$J$5:.$J$243];[.J15])")

    def test_anchored_column_relative_row_moves(self):
        self.assertEqual(odsformula.shift_formula("of:=[.$G5]/[.$H5]", 1), "of:=[.$G6]/[.$H6]")

    def test_sheet_names_with_digits_are_left_alone(self):
        formula = "of:=[$'Plan 2027'.B5]+[$Settings.$A$14]"
        self.assertEqual(odsformula.shift_formula(formula, 2), "of:=[$'Plan 2027'.B7]+[$Settings.$A$14]")

    def test_ranges_shift_both_ends(self):
        self.assertEqual(odsformula.shift_formula("of:=SUM([.C5:.C84])", 1), "of:=SUM([.C6:.C85])")

    def test_strings_outside_references_are_untouched(self):
        self.assertEqual(odsformula.shift_formula('of:=IF([.A5]="B12";1;2)', 1), 'of:=IF([.A6]="B12";1;2)')


class FixtureWorkbookTest(unittest.TestCase):
    """Every formula row of a data table is its column's first formula, shifted: so a writer that only knows the
    prototype row can produce the rest."""

    def assert_rows_are_shifted_copies(self, sheet_name, last_row=None):
        cells = odsformula.formula_cells(FIXTURE, sheet_name)
        first_formula_by_column = {}
        for (row, column), formula in sorted(cells.items()):
            first_formula_by_column.setdefault(column, (row, formula))

        mismatches = []
        for (row, column), formula in cells.items():
            if last_row is not None and row > last_row:
                continue
            first_row, first_formula = first_formula_by_column[column]
            if odsformula.shift_formula(first_formula, row - first_row) != formula:
                mismatches.append((row + 1, column))

        self.assertEqual(mismatches, [], "%s rows that are not shifted copies" % sheet_name)
        return cells

    def test_plantings(self):
        cells = self.assert_rows_are_shifted_copies("Plantings", last_row=LAST_FIXED_RANGE_ROW)
        self.assertGreater(len(cells), 10000)

    def test_varieties(self):
        self.assert_rows_are_shifted_copies("Varieties")

    def test_no_reference_hides_in_indirect_or_offset(self):
        with zipfile.ZipFile(FIXTURE) as archive:
            content = archive.read("content.xml").decode("utf-8")
        self.assertIsNone(re.search(r'table:formula="[^"]*\b(INDIRECT|OFFSET)\(', content))


if __name__ == "__main__":
    unittest.main()
