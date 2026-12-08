"""Stored formula results for a workbook garden writes (#13): garden/model's values in the formula cells.

LibreOffice does not recalculate an ODF file it did not save, by default ("Never recalculate"), and it trusts the
results stored in it. So the workbook `odswrite` makes carries the results garden calculated, the same values
LibreOffice would (tests/test_model.py checks them against LibreOffice's): any program that opens the workbook, or
reads it without calculating (garden's own `odsread`), sees the right numbers. The formulas stay, so editing a cell in
LibreOffice recalculates as usual.

Each sheet's results are placed by its header names, the way tests/model_expected.py reads them back.
"""
import datetime
import decimal

from .odswrite import CALCEXT, OFFICE, TABLE, TEXT, clear_value, is_formula, row_cell
import xml.etree.ElementTree as ElementTree

WEEKLY_HEADER_ROW = 4              # 1-based, as on the sheet
BUDGET_BAG_HEADER_ROW = 5
BUDGET_WEEK_HEADER_ROW = 31
BUDGET_SUMMARY_CELLS = {
    "B13": ("bag_totals", "peak_bags_in_use"), "D13": ("bag_totals", "bag_cost"),
    "E13": ("bag_totals", "soil_cu_ft"), "F13": ("bag_totals", "soil_cost"), "G13": ("bag_totals", "total_cost"),
    "B14": ("summary", "indoor_start_pairs_out_of_sync"), "B15": ("summary", "annual_soil_topup_cost"),
    "B16": ("summary", "weeks_with_no_food_harvest"), "B17": ("summary", "weeks_in_plan"),
    "B18": ("summary", "projected_harvest_lb"),
}
HARVEST_VALUE_ROWS = {
    21: "value_of_enabled_plantings", 23: "revenue_per_soil_gallon", 24: "bag_and_soil_cost",
    25: "value_minus_cost", 26: "harvest_with_no_price_lb", 27: "share_of_harvest_with_a_price",
}
PRICE_KIND_BY_COLUMN = {"B": "wholesale", "C": "retail", "D": "farmers_market"}
PRICE_RATIO_CELLS = {"V5": "average", "V6": "count", "V7": "median", "V8": "lowest", "V9": "highest"}


def store_result(cell, value):
    """Write a formula's result the way LibreOffice stores one: a number (15 significant digits, as LibreOffice
    keeps them), a date, text, or a blank (an empty paragraph and no type). Returns True when the cell is a formula."""
    if not is_formula(cell):
        return False
    clear_value(cell)
    if isinstance(value, bool):
        value = float(value)

    if isinstance(value, datetime.date):
        cell.set(OFFICE + "value-type", "date")
        cell.set(OFFICE + "date-value", value.isoformat())
        cell.set(CALCEXT + "value-type", "date")
    elif isinstance(value, (int, float)):
        cell.set(OFFICE + "value-type", "float")
        cell.set(OFFICE + "value", libreoffice_digits(value))
        cell.set(CALCEXT + "value-type", "float")
    elif value is None or value == "":
        ElementTree.SubElement(cell, TEXT + "p")
    else:
        cell.set(OFFICE + "value-type", "string")
        cell.set(OFFICE + "string-value", str(value))
        cell.set(CALCEXT + "value-type", "string")
        paragraph = ElementTree.SubElement(cell, TEXT + "p")
        paragraph.text = str(value)
    return True


def libreoffice_digits(number):
    """The number as LibreOffice stores it: its shortest decimal form rounded half up to 15 significant digits
    (6.643598615916955 is stored as 6.64359861591696, where '%.15g' would give ...695)."""
    shortest = decimal.Decimal(repr(float(number)))
    if shortest == 0:
        return "0"
    exponent = shortest.adjusted() - 14                       # keep 15 significant digits
    rounded = shortest.quantize(decimal.Decimal(1).scaleb(exponent), rounding=decimal.ROUND_HALF_UP)
    return repr(float(rounded))


def has_result(cell):
    """A formula cell carries a stored result: a typed value, or LibreOffice's blank (an empty paragraph)."""
    return cell.get(OFFICE + "value-type") is not None or cell.find(TEXT + "p") is not None


ATTENTION = ("ATTENTION: %d indoor-start pair(s) out of sync. Seed row and starts row need the same bags_to_plant. "
             "See the red cells in bags_to_plant and pair_check.")


# ------------------------------------------------------------------------------------------------ placing results
def header_names(worksheet, header_row_index, width=200):
    from .odswrite import cell_text
    row = worksheet.row(header_row_index)
    return [cell_text(row_cell(row, column)) or None for column in range(width)]


def fill_table(worksheet, header_row_index, result_rows, names=None):
    """Put each result row's values under the header names it shares, from the row below the header. Returns the
    number of formula cells filled."""
    names = names or header_names(worksheet, header_row_index)
    filled = 0
    for offset, values in enumerate(result_rows):
        row = worksheet.row(header_row_index + 1 + offset)
        for column, name in enumerate(names):
            if name and name in values:
                filled += store_result(row_cell(row, column), values[name])
    return filled


def fill_row(worksheet, row_index, names, values):
    row = worksheet.row(row_index)
    return sum(store_result(row_cell(row, column), values[name])
               for column, name in enumerate(names) if name and name in values)


def fill_budget_week_header(budget, bag_size_rows):
    """The weekly block's bag-size headings are formulas (=Settings A14 ...): their results are the bag sizes, in
    Settings order, which the bag-size table lists in the same order."""
    row = budget.row(BUDGET_WEEK_HEADER_ROW - 1)
    filled = 0
    sizes = iter(size_row["bag_size_gal"] for size_row in bag_size_rows)
    for column in range(60):
        cell = row_cell(row, column)
        if is_formula(cell) and "Settings" in cell.get(TABLE + "formula"):
            filled += store_result(cell, next(sizes, None))
    return filled


def fill_cell(worksheet, reference, value):
    return store_result(worksheet.cell_by_reference(reference), value)


def budget_week_names(worksheet):
    """The weekly block's headers: bag-size columns are headed by numbers (3, 5 ...) -> bags_in_use_3_gal."""
    from .odswrite import cell_text
    row = worksheet.row(BUDGET_WEEK_HEADER_ROW - 1)
    names = []
    for column in range(60):
        cell = row_cell(row, column)
        text = cell_text(cell)
        number = cell.get(OFFICE + "value")
        if number is not None and cell.get(OFFICE + "value-type") == "float":
            names.append("bags_in_use_%s_gal" % ("%g" % float(number)).replace(".", "_"))
        else:
            names.append(text or None)
    return names


def store_model_results(document, results, layout):
    """Fill every formula cell garden/model calculates. Returns {sheet: cells filled}."""
    filled = {}

    for table_name, results_rows in (("plantings", results.plantings), ("market_prices", results.market_prices),
                                     ("seed_costs", results.seed_costs)):
        table_layout = layout[table_name]
        worksheet = document.sheet(table_layout["sheet"])
        filled[table_layout["sheet"]] = fill_table(worksheet, table_layout["header_row"], results_rows)

    varieties_layout = layout["varieties"]
    variety_rows = [{"plantings": rows, "bags_enabled": bags} for rows, bags in results.variety_counts.values()]
    filled["Varieties"] = fill_table(document.sheet("Varieties"), varieties_layout["header_row"], variety_rows)

    vendors_layout = layout["seed_vendors"]
    vendor_rows = [{"costs_recorded": count} for count in results.vendor_counts.values()]
    filled["Seed vendors"] = fill_table(document.sheet("Seed vendors"), vendors_layout["header_row"], vendor_rows)

    market = document.sheet("Market Prices")
    for reference, item in PRICE_RATIO_CELLS.items():
        filled["Market Prices"] += fill_cell(market, reference, results.price_ratios[item])

    weekly = document.sheet("Weekly")
    weekly_names = header_names(weekly, WEEKLY_HEADER_ROW - 1)
    filled["Weekly"] = fill_table(weekly, WEEKLY_HEADER_ROW - 1, results.weekly, names=weekly_names)
    totals_row = WEEKLY_HEADER_ROW + len(results.weekly)                     # 0-based: the row under the weeks
    filled["Weekly"] += fill_row(weekly, totals_row, weekly_names, results.weekly_totals)
    summary_column = weekly_names.index("total_actions")
    filled["Weekly"] += store_result(weekly.cell(totals_row + 1, summary_column),
                                     results.weekly_summary["enabled_plantings"])
    filled["Weekly"] += store_result(weekly.cell(totals_row + 2, summary_column),
                                     results.weekly_summary["actions_outside_weeks_shown"])

    plantings = document.sheet(layout["plantings"]["sheet"])
    out_of_sync = results.budget["summary"]["indoor_start_pairs_out_of_sync"]
    filled[layout["plantings"]["sheet"]] += fill_cell(plantings, "A3", ATTENTION % out_of_sync if out_of_sync else "")

    budget = document.sheet("Budget")
    filled["Budget"] = fill_budget_week_header(budget, results.budget["bag_sizes"])
    filled["Budget"] += fill_table(budget, BUDGET_BAG_HEADER_ROW - 1, results.budget["bag_sizes"])
    filled["Budget"] += fill_table(budget, BUDGET_WEEK_HEADER_ROW - 1, results.budget["weeks"],
                                   names=budget_week_names(budget))
    for reference, (section, item) in BUDGET_SUMMARY_CELLS.items():
        filled["Budget"] += fill_cell(budget, reference, results.budget[section][item])
    for row_number, item in HARVEST_VALUE_ROWS.items():
        for column, kind in PRICE_KIND_BY_COLUMN.items():
            filled["Budget"] += fill_cell(budget, "%s%d" % (column, row_number), results.budget["value"][kind][item])
    filled["Budget"] += fill_cell(budget, "D22", results.budget["value"]["farmers_market"]["placeholder_value"])
    filled["Budget"] += fill_cell(budget, "B19", results.budget["summary"]["yield_after_weekly_view_lb"])

    settings = document.sheet("Settings")
    filled["Settings"] = 0
    for row_number in range(14, 21):
        gallons_cell = settings.cell_by_reference("A%d" % row_number)
        gallons = gallons_cell.get(OFFICE + "value")
        if gallons is not None and float(gallons) in results.soil_cu_ft_by_bag_size:
            filled["Settings"] += fill_cell(settings, "C%d" % row_number,
                                            results.soil_cu_ft_by_bag_size[float(gallons)])
    return filled
