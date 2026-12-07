"""What LibreOffice calculated in a workbook, by sheet and column name, for checking garden.model against it.

    expected = read_expected("tests/fixtures/garden_plan_2027.ods")
    expected.plantings[0]["in_bag_date"]          # the value of the first planting row's in_bag_date cell
"""
import dataclasses
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from garden.odsread import read_ods          # noqa: E402

PLANTINGS_HEADER_ROW = 4
WEEKLY_HEADER_ROW = 4
WEEKLY_WEEKS = 80
BUDGET_BAG_HEADER_ROW = 5
BUDGET_WEEK_HEADER_ROW = 31
BUDGET_WEEKS = 79
MARKET_PRICES_HEADER_ROW = 4
SEED_COSTS_HEADER_ROW = 4


@dataclasses.dataclass
class Expected:
    plantings: list
    weekly: list
    budget_bag_sizes: list
    budget_weeks: list
    budget_cells: dict             # {"B18": value, ...} for the Budget summary block
    market_prices: list
    price_ratio_cells: dict        # {"V5": average, ...}
    seed_costs: list
    varieties: list
    seed_vendors: list
    settings_cells: dict


def read_expected(path):
    sheets = read_ods(path)
    plantings = table(sheets["Plantings"], PLANTINGS_HEADER_ROW, key="species_variety")
    return Expected(
        plantings=plantings,
        weekly=table(sheets["Weekly"], WEEKLY_HEADER_ROW)[:WEEKLY_WEEKS],
        budget_bag_sizes=table(sheets["Budget"], BUDGET_BAG_HEADER_ROW)[:7],
        budget_weeks=budget_week_table(sheets["Budget"]),
        budget_cells=cells(sheets["Budget"], range(6, 28), "ABCDEFG"),
        market_prices=table(sheets["Market Prices"], MARKET_PRICES_HEADER_ROW, key="variety"),
        price_ratio_cells=cells(sheets["Market Prices"], range(5, 10), "V"),
        seed_costs=table(sheets["Seed costs"], SEED_COSTS_HEADER_ROW, key="observed_date"),
        varieties=table(sheets["Varieties"], 4, key="variety"),
        seed_vendors=table(sheets["Seed vendors"], 4, key="vendor"),
        settings_cells=cells(sheets["Settings"], range(14, 21), "AC"),
    )


def table(rows, header_row, key=None):
    """[{header: value}] for the rows under a header row, up to the first row whose key column is blank."""
    header = [value for value, _ in rows[header_row - 1]]
    out = []
    for row in rows[header_row:]:
        values = {name: normalise(row[i][0]) if i < len(row) else None
                  for i, name in enumerate(header) if name}
        if key is not None and values.get(key) in (None, ""):
            break
        if key is None and all(value is None for value in values.values()):
            break
        out.append(values)
    return out


def budget_week_table(rows):
    """The Budget's weekly block. Its bag-size columns are headed by numbers (3, 5, 7 ...): named bags_in_use_3_gal."""
    header = []
    for value, _ in rows[BUDGET_WEEK_HEADER_ROW - 1]:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            header.append("bags_in_use_%s_gal" % ("%g" % value).replace(".", "_"))
        else:
            header.append(value)
    out = []
    for row in rows[BUDGET_WEEK_HEADER_ROW:BUDGET_WEEK_HEADER_ROW + BUDGET_WEEKS]:
        out.append({name: normalise(row[i][0]) if i < len(row) else None for i, name in enumerate(header) if name})
    return out


def cells(rows, row_numbers, column_letters):
    out = {}
    for number in row_numbers:
        row = rows[number - 1] if number - 1 < len(rows) else []
        for letter in column_letters:
            index = ord(letter) - ord("A")
            out["%s%d" % (letter, number)] = normalise(row[index][0]) if index < len(row) else None
    return out


def normalise(value):
    """Dates as datetime.date, empty text as None; numbers and other text as they are."""
    if value == "":
        return None
    if isinstance(value, str) and len(value) >= 10 and value[4] == "-" and value[7] == "-" and value[:4].isdigit():
        try:
            return datetime.date.fromisoformat(value[:10])
        except ValueError:
            return value
    return value
