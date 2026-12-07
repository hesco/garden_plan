"""The Weekly sheet: what goes into the ground each week.

One row per Monday-to-Sunday week from the plan's first week. Counted are the enabled plantings (bags above 0) whose
action date falls in the week, by kind of action. An indoor start appears twice: when the seed is sown indoors, and
again when it is transplanted.
"""
import datetime

from .numbers import iso_week_label, number_or_zero

WEEKS_SHOWN = 80
ACTION_COLUMNS = {                         # Weekly column: which planting row types it counts
    "start_indoors": lambda row_type: row_type == "start indoors",
    "transplant": lambda row_type: row_type == "transplant",
    "direct_sow": lambda row_type: row_type == "direct sow",
    "plant_propagules": lambda row_type: str(row_type).startswith("plant "),   # slips, cuttings, crowns, tubers ...
}


def calculate_weekly(plantings, calculated_rows, first_week, weeks=WEEKS_SHOWN):
    """([week rows], totals row, summary dict)."""
    week_rows = []
    for week_number in range(weeks):
        week_start = first_week + datetime.timedelta(weeks=week_number)
        week_rows.append(week_row(week_start, plantings, calculated_rows))

    totals = {column: sum(row[column] for row in week_rows)
              for column in list(ACTION_COLUMNS) + ["total_actions", "seeds_or_plants_qty"]}

    enabled_rows = sum(1 for planting in plantings if number_or_zero(planting["bags_to_plant"]) > 0)
    summary = {
        "enabled_plantings": enabled_rows,
        "actions_outside_weeks_shown": enabled_rows - totals["total_actions"],
    }
    return week_rows, totals, summary


def week_row(week_start, plantings, calculated_rows):
    week_end = week_start + datetime.timedelta(days=7)          # the next Monday, not included

    def in_week(calculated):
        day = calculated["action_date"]
        return day is not None and week_start <= day < week_end

    row = {"week_start": week_start, "iso_week": iso_week_label(week_start)}
    for column, counts_row_type in ACTION_COLUMNS.items():
        row[column] = sum(1 for planting, calculated in zip(plantings, calculated_rows)
                          if in_week(calculated)
                          and counts_row_type(planting["row_type"])
                          and number_or_zero(planting["bags_to_plant"]) > 0)

    row["total_actions"] = sum(row[column] for column in ACTION_COLUMNS)
    row["seeds_or_plants_qty"] = sum(calculated["qty_to_plant"] for calculated in calculated_rows if in_week(calculated))
    row["crops_listed"] = ("nothing to plant" if row["total_actions"] == 0
                           else "see Plantings, calendar_key starts with " + row["iso_week"])
    return row
