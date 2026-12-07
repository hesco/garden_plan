"""Read and copy OpenDocument spreadsheet formulas without LibreOffice (#13).

`garden sheet build` copies each table's prototype formula row down to every data row. Today LibreOffice does that
through UNO (copyRange adjusts the references). This module does the same on the formula text, so a workbook can be
written with odfpy or plain XML:

- `shift_formula` moves the relative row numbers in a formula, the way copying a cell down does.
- `formula_cells` reads every formula cell of a sheet straight from content.xml.

Only row shifts are needed: a planting row is copied down, never across. Rows anchored with `$` stay put, as do
whole-sheet names. The workbook uses no INDIRECT or OFFSET (checked in tests/test_odsformula.py), so every reference
is in the text where it can be shifted.
"""
import re
import zipfile
import xml.etree.ElementTree as ElementTree

TABLE_NAMESPACE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
TABLE = "{%s}" % TABLE_NAMESPACE

REFERENCE = re.compile(r"\[[^\]]*\]")                     # [.A5], [$Plantings.$J$5:.$J$243], ['Seed costs'.C5]
CELL_ADDRESS = re.compile(r"^(\$?[A-Z]{1,3})(\$?)(\d+)")  # column, row anchor, row number


def shift_formula(formula, row_offset):
    """The formula as it reads `row_offset` rows further down (negative: further up)."""
    def shift_reference(match):
        return shift_one_reference(match.group(0), row_offset)

    return REFERENCE.sub(shift_reference, formula)


def shift_one_reference(reference, row_offset):
    """Shift one bracketed reference. Cell addresses follow a dot; the text before a dot is a sheet name, which may
    hold digits of its own and is never changed."""
    pieces = reference[1:-1].split(":")
    return "[" + ":".join(shift_address_piece(piece, row_offset) for piece in pieces) + "]"


def shift_address_piece(piece, row_offset):
    """`$Sheet.$A5` or `.A5`: keep the sheet part, shift the address after the last dot unless its row is `$`."""
    sheet_part, dot, address = piece.rpartition(".")
    if not dot:
        return piece

    match = CELL_ADDRESS.match(address)
    if not match:
        return piece

    column, row_anchor, row_number = match.groups()
    if row_anchor:
        return piece

    shifted_row = int(row_number) + row_offset
    return "%s.%s%d%s" % (sheet_part, column, shifted_row, address[match.end():])


def formula_cells(workbook_path, sheet_name):
    """{(row_index, column_index): formula} for one sheet, 0-based, read from the .ods without LibreOffice."""
    with zipfile.ZipFile(workbook_path) as archive:
        content = archive.read("content.xml")

    for table in ElementTree.fromstring(content).iter(TABLE + "table"):
        if table.get(TABLE + "name") == sheet_name:
            return formulas_in_table(table)
    raise KeyError("no sheet %r in %s" % (sheet_name, workbook_path))


def formulas_in_table(table):
    """Walk rows and cells, honouring the repeat counts that ODF uses to compress identical rows and cells."""
    cells = {}
    row_index = 0
    for row in table.iter(TABLE + "table-row"):
        row_repeat = int(row.get(TABLE + "number-rows-repeated", 1))
        column_index = 0

        for cell in row:
            column_repeat = int(cell.get(TABLE + "number-columns-repeated", 1))
            formula = cell.get(TABLE + "formula")
            if formula:
                for repeated_row in range(row_repeat):
                    for repeated_column in range(column_repeat):
                        cells[(row_index + repeated_row, column_index + repeated_column)] = formula
            column_index += column_repeat

        row_index += row_repeat
    return cells
