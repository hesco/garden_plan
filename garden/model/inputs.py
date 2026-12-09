"""Read everything the calculations need from the database, once, into plain Python values.

The Settings table keeps the workbook's layout (one row per sheet line, columns a, b, c). Values are found by their
label in column a, not by line number, so a gardener who inserts a line does not break the plan.
"""
import dataclasses
import datetime
import re

from ..db import GardenError
from .numbers import as_date, is_blank, is_number


class PlanIncomplete(GardenError):
    """The garden has no plan to calculate yet: Settings or the first weeks are missing (#113). Commands that only
    change shared data (seed apply, data dump) go on without the calculation; the report and plan commands stop."""

ANCHOR_NAME = re.compile(r"^(NOW|LSF|FFF)\d\d$")

# Settings labels (column a) the calculations read
SOIL_COST_PER_CU_FT = "soil_cost_per_cu_ft_usd"
GALLONS_TO_CU_FT = "gallons_to_cu_ft"
SOIL_TOPUP_FRACTION = "annual_soil_topup_fraction"
SEED_OVERAGE_FACTOR = "seed_overage_factor"
WINTER_GROWTH_FACTOR = "winter_growth_factor"
WINTER_STALLS = [("winter1_stall_start", "winter1_stall_end"), ("winter2_stall_start", "winter2_stall_end")]
BAG_SIZE_HEADER = "bag_size_gal"
MONTH_HEADER = "month_number"


@dataclasses.dataclass
class BagSize:
    gallons: float
    price_per_bag: float


@dataclasses.dataclass
class PlanSettings:
    """The Settings sheet, as values."""

    anchor_dates: dict              # {"LSF27": date, ...}
    bag_sizes: list                 # [BagSize, ...] in sheet order
    soil_cost_per_cu_ft: float
    gallons_to_cu_ft: float
    soil_topup_fraction: float
    seed_overage_factor: float
    winter_stalls: list             # [(first day, last day), ...]
    winter_growth_factor: float     # share of normal growth pace during a stall (0.3 = 30 %)
    germination_multiplier: dict    # {month number: how many times longer seed takes to emerge}


@dataclasses.dataclass
class PlanInputs:
    settings: PlanSettings
    plantings: list                 # [dict] in plan order (column names as in the plantings table)
    varieties: dict                 # {variety: dict}
    market_prices: list             # [dict] in sheet order
    seed_costs: list                # [dict] in sheet order
    seed_vendors: list              # [dict]
    weekly_first_week: datetime.date
    budget_first_week: datetime.date


def read_inputs(con):
    """Every input of the plan's calculations, from the database."""
    return PlanInputs(
        settings=read_settings(con),
        plantings=_rows(con, "SELECT * FROM plantings ORDER BY ord"),
        varieties={row["variety"]: row for row in _rows(con, "SELECT * FROM varieties ORDER BY ord")},
        market_prices=_rows(con, "SELECT * FROM market_prices ORDER BY ord"),
        seed_costs=_rows(con, "SELECT * FROM seed_costs ORDER BY ord"),
        seed_vendors=_rows(con, "SELECT * FROM seed_vendors"),
        weekly_first_week=_first_week(con, "Weekly"),
        budget_first_week=_first_week(con, "Budget"),
    )


def read_settings(con):
    lines = con.execute("SELECT a, b FROM settings ORDER BY line").fetchall()
    by_label = {str(label): value for label, value in lines if not is_blank(label)}

    def required(label):
        if label not in by_label or is_blank(by_label[label]):
            raise PlanIncomplete("Settings has no value for %s; `garden data check` lists what is missing." % label)
        return by_label[label]

    return PlanSettings(
        anchor_dates={str(label): as_date(value) for label, value in lines
                      if ANCHOR_NAME.match(str(label or "")) and not is_blank(value)},
        bag_sizes=[BagSize(gallons, price) for gallons, price in _section(lines, BAG_SIZE_HEADER)],
        soil_cost_per_cu_ft=required(SOIL_COST_PER_CU_FT),
        gallons_to_cu_ft=required(GALLONS_TO_CU_FT),
        soil_topup_fraction=required(SOIL_TOPUP_FRACTION),
        seed_overage_factor=required(SEED_OVERAGE_FACTOR),
        winter_stalls=[(as_date(required(start)), as_date(required(end))) for start, end in WINTER_STALLS],
        winter_growth_factor=required(WINTER_GROWTH_FACTOR),
        germination_multiplier={int(month): factor for month, factor in _section(lines, MONTH_HEADER)},
    )


def _section(lines, header):
    """The (a, b) pairs of the numeric rows that follow a section's header row, up to the first non-numeric row."""
    rows, inside = [], False
    for label, value in lines:
        if label == header:
            inside = True
            continue
        if inside:
            if not is_number(label):
                break
            rows.append((label, value))
    return rows


def _first_week(con, sheet):
    row = con.execute("SELECT value FROM sheet_inputs WHERE sheet = ? AND label = 'week_start'", (sheet,)).fetchone()
    if not row:
        raise PlanIncomplete("No first week for the %s sheet (sheet_inputs); `garden init` writes it." % sheet)
    return as_date(row[0])


def _rows(con, sql):
    cursor = con.execute(sql)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, values)) for values in cursor]
