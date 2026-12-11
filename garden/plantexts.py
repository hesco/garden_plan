"""Texts in the workbook template that describe the plan: its year, zone, place, start, horizon and weeks (#32).

The template was written for the 2027 plan at the example site, zone 8b. data/templates/plan_texts.csv lists each such
cell with the text the template has and the same text with {placeholders}; `garden sheet build` writes the filled
text. A cell whose text is not the one listed (someone rewrote it) is left alone and reported. Dated history entries
in the Read me ("ADDED PLANTINGS (2026-11-29)") are history, not the plan, and are not listed.

No LibreOffice here: plan_values() and filled_texts() return data; sheet.build writes the cells.
"""
import csv
import datetime
import os
import re

from . import config, paths

PLAN_TEXTS_FILE = os.path.join("templates", "plan_texts.csv")
DEFAULT_PLACE = "the example site"        # a garden made without a postal code (Lawrence, KS, 66044; #169)
TEMPLATE_ZONE = "8b"                        # the workbook template's own zone (its crop estimates were made for 8b)
HORIZON_MONTH_DAY = (5, 31)                 # plantings and perennials run to May 31 of the year after the plan year
BUDGET_WEEKS = 79                           # the Budget's weekly view (garden.model.budget.WEEKS_SHOWN)


def read_plan_texts(data_folder):
    """[{"sheet", "cell", "template_text", "plan_text"}] from the data folder's templates, else the shipped ones."""
    for folder in (data_folder, paths.shipped_data()):
        path = os.path.join(folder, PLAN_TEXTS_FILE)
        if os.path.exists(path):
            with open(path, newline="", encoding="utf-8") as texts_file:
                return list(csv.DictReader(texts_file))
    return []


def plan_values(connection, data_folder):
    """{placeholder: text} for this garden: from its Settings, sheet inputs and garden.toml."""
    anchors = {str(name): str(value) for name, value in connection.execute("SELECT a, b FROM settings")
               if name and re.match(r"^(NOW|LSF|FFF)\d\d$", str(name))}
    spring = sorted(name for name in anchors if name.startswith("LSF"))
    fall = sorted(name for name in anchors if name.startswith("FFF"))
    starts = sorted(name for name in anchors if name.startswith("NOW"))
    year = 2000 + int(spring[0][3:]) if spring else datetime.date.today().year + 1

    budget_first = sheet_input(connection, "Budget", "A32")
    budget_last = budget_first + datetime.timedelta(weeks=BUDGET_WEEKS - 1) if budget_first else None
    garden_settings = garden_toml(data_folder)

    return {
        "year": str(year),
        "zone": str(garden_zone(garden_settings)),
        "place_name": place_name(garden_settings),
        "start_anchor": starts[0] if starts else "NOW",
        "start": anchors.get(starts[0], "") if starts else "",
        "horizon_end": datetime.date(year + 1, *HORIZON_MONTH_DAY).isoformat(),
        "last_spring_frost": month_day(anchors.get(spring[0])) if spring else "",
        "first_fall_frost": month_day(anchors.get(fall[0])) if fall else "",
        "budget_first_week": budget_first.isoformat() if budget_first else "",
        "budget_weeks": str(BUDGET_WEEKS),
        "budget_last_week": budget_last.isoformat() if budget_last else "",
        "budget_last_day": (budget_last + datetime.timedelta(days=6)).isoformat() if budget_last else "",
    }


def filled_texts(connection, data_folder):
    """[(sheet, cell, template text, filled text)] for every listed cell."""
    values = plan_values(connection, data_folder)
    return [(row["sheet"], row["cell"], row["template_text"], row["plan_text"].format(**values))
            for row in read_plan_texts(data_folder)]


def garden_toml(data_folder):
    workspace = paths._ws_of(data_folder)
    if not workspace:
        return {}
    try:
        return config.read(os.path.join(workspace, paths.CONFIG_NAME))
    except (OSError, ValueError):
        return {}


def garden_zone(garden_settings):
    """The garden's zone. A data folder with no garden.toml (made by `garden data import-ods` alone) takes its frost
    dates from the workbook, so it keeps the template's zone too, and its workbook rebuilds as it was (rule 2); a
    garden.toml without a zone gets the example site's (#169)."""
    if not garden_settings:
        return TEMPLATE_ZONE
    return config.get(garden_settings, "site.zone") or config.KEYS["site.zone"][1]


def place_name(garden_settings):
    """Where the frost dates are for: the postal code you gave `garden init`, else the example site."""
    postal_code = config.get(garden_settings, "site.postal_code")
    if postal_code:
        return "postal code %s" % postal_code
    return DEFAULT_PLACE


def sheet_input(connection, sheet, cell):
    found = connection.execute("SELECT value FROM sheet_inputs WHERE sheet = ? AND cell = ?", (sheet, cell)).fetchone()
    if not found or not found[0]:
        return None
    return datetime.date.fromisoformat(str(found[0])[:10])


def month_day(iso_date):
    """2027-03-20 -> "Mar 20"."""
    if not iso_date:
        return ""
    day = datetime.date.fromisoformat(str(iso_date)[:10])
    return "%s %d" % (day.strftime("%b"), day.day)
