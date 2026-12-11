"""The plan as a calendar (#14, `garden cal`): an .ics file any calendar app imports (iCalendar, RFC 5545).

By default, one all-day event a week, on its Monday, for the weeks with something to do: "this is the week to start
seed indoors for kale and basil, and to sow beets", each task with its own date in the event's description, and a
reminder at 8 in the morning. Fewer, more informative alerts than one per task (the maintainer, 2026-12-08); `each`
gives one event per task instead. Harvests are left out unless asked for: a grower walking the garden sees when a
crop is ready (with_harvest adds them, harvest_only gives only them, e.g. for whoever preserves the food).
Every event has a stable UID (the planting's key, or the week and calendar), so importing a newer file updates events
instead of duplicating them. Dates come from garden.model (they include the winter slowdown and any
planted_date_actual). Later task kinds (feeding, #100; measuring the sun at the equinoxes, #124) join the same weeks.

No printing (#25): calendar_events() returns data, ics_text() the file's text.
"""
import dataclasses
import datetime
import hashlib

from . import model
from .model import inputs as plan_inputs
from .model.numbers import number_or_zero

PRODUCT_ID = "-//hesco//garden_plan//EN"
ACTION_WORDS = {
    "start indoors": "Start seed indoors",
    "transplant": "Transplant",
    "direct sow": "Sow in the bag",
}
LINE_LIMIT = 75                             # octets per line before folding (RFC 5545 3.1)


HARVEST = "Harvest begins"
SOIL_TEMPERATURE = "Measure soil temperature"
DEFAULT_MARGIN_WEEKS = 6           # weeks before the first fall frost and after the last spring frost (#189)
SOIL_TEMPERATURE_HOW = ("Early in the morning (the day's low), with a soil thermometer: at seed depth (about 2 in) and "
                        "in the root zone (4 to 6 in), in each size of bag and each bed growing through the cold. "
                        "Write down the date, time, where, depth and temperature: see docs/ag_science/soil_temp.md. garden will "
                        "take these readings (#181); they help project how plants grow through winter (docs/ag_science/winter.md).")
WEEKLY, EACH = "weekly", "each"             # calendar.events in garden.toml
REMINDER_HOUR = 8                           # a weekly event's reminder: 8 in the morning of its Monday


@dataclasses.dataclass
class CalendarEvent:
    uid: str
    day: datetime.date
    summary: str
    description: str
    action: str = ""                        # "Start seed indoors", "Sow in the bag", HARVEST ...
    name: str = ""                          # the variety, short
    reminder: bool = False                  # a VALARM at REMINDER_HOUR on the day


def calendar_events(connection, harvest="no", since=None, winter=False, soil_temperature=True,
                    margin_weeks=DEFAULT_MARGIN_WEEKS):
    """[CalendarEvent], one per task, for the enabled plantings, by date. harvest: "no" (default), "with" or "only".
    since: leave out events before this date. winter: the grower keeps gardening in the cold (growing.winter).
    soil_temperature: False leaves out the weekly soil-temperature reminder (#180); margin_weeks widens it on either
    side of the frosts (#189)."""
    inputs = plan_inputs.read_inputs(connection)
    results = model.calculate_from_inputs(inputs)
    events = []
    for planting, calculated in zip(inputs.plantings, results.plantings):
        bags = number_or_zero(planting["bags_to_plant"])
        if bags <= 0 or str(planting.get("status") or "") == "done":
            continue
        events.extend(planting_events(planting, calculated, bags, harvest != "no"))
    if harvest != "only" and soil_temperature:
        events.extend(soil_temperature_events(inputs, results, winter, margin_weeks))
    if harvest == "only":
        events = [event for event in events if event.action == HARVEST]
    if since:
        events = [event for event in events if event.day >= since]
    return sorted(events, key=lambda event: (event.day, event.summary))


def weekly_events(events, calendar_name):
    """One event per week with tasks, on its Monday: the tasks grouped by action, each with its own date."""
    weeks = {}
    for event in events:
        monday = event.day - datetime.timedelta(days=event.day.weekday())
        weeks.setdefault(monday, []).append(event)
    return [week_event(monday, tasks, calendar_name) for monday, tasks in sorted(weeks.items())]


def week_event(monday, tasks, calendar_name):
    by_action = {}
    for task in tasks:
        by_action.setdefault(task.action, []).append(task)

    summary = "Garden this week: " + " · ".join(
        "%s %s" % (SHORT_ACTIONS.get(action, action.lower()), ", ".join(unique(brief(task.name) for task in group)))
        for action, group in by_action.items())

    lines = ["Week of %s" % monday.isoformat()]
    for action, group in by_action.items():
        lines.append("")
        lines.append(action + ":")
        for task in group:
            detail = task.description.split("\n")[1] if "\n" in task.description else ""
            lines.append("  %s %s: %s%s" % (task.day.strftime("%a"), task.day.isoformat(), task.name,
                                            ", " + detail if detail and action != HARVEST else ""))
        if action == SOIL_TEMPERATURE:
            lines.append("  " + SOIL_TEMPERATURE_HOW)
    year, week, _ = monday.isocalendar()
    scope = hashlib.sha1(calendar_name.encode("utf-8")).hexdigest()[:8]
    return CalendarEvent("week-%d-W%02d-%s@garden-plan" % (year, week, scope), monday, summary, "\n".join(lines),
                         reminder=True)


SHORT_ACTIONS = {"Start seed indoors": "start indoors", "Sow in the bag": "sow", "Transplant": "transplant",
                 SOIL_TEMPERATURE: "measure soil temperature",
                 HARVEST: "harvest"}


def brief(name):
    """A variety's name for a one-line summary: 'Kale (variety TBD)' -> 'Kale'. The description keeps it whole."""
    return name.replace(" (variety TBD)", "")


def unique(names):
    return list(dict.fromkeys(names))


def planting_events(planting, calculated, bags, include_harvest):
    name = planting["species_variety"]
    key = "|".join(str(planting[part]) for part in ("species_variety", "planting_id", "row_type", "planting_number"))
    found = []
    if calculated["action_date"]:
        action = ACTION_WORDS.get(planting["row_type"], str(planting["row_type"]).capitalize())
        quantity = int(number_or_zero(calculated["qty_to_plant"]))
        details = ["%s: %s" % (action, name),
                   "%g bag(s); %d seeds or plants" % (bags, quantity) if quantity else "%g bag(s)" % bags,
                   "Planting %s, #%s" % (planting["planting_id"], planting["planting_number"])]
        if calculated["first_harvest_date"]:
            details.append("First harvest about %s" % calculated["first_harvest_date"].isoformat())
        found.append(CalendarEvent(uid_for(key, "action"), calculated["action_date"],
                                   "%s: %s" % (action, short_name(name)), "\n".join(details),
                                   action=action, name=short_name(name)))
    if include_harvest and calculated["first_harvest_date"] and planting["row_type"] != "start indoors":
        window_end = calculated["harvest_window_end"]
        description = "Harvest window %s to %s" % (calculated["first_harvest_date"].isoformat(),
                                                   window_end.isoformat() if window_end else "?")
        found.append(CalendarEvent(uid_for(key, "harvest"), calculated["first_harvest_date"],
                                   "%s: %s" % (HARVEST, short_name(name)), description,
                                   action=HARVEST, name=short_name(name)))
    return found


# ----------------------------------------------------------------------------------------------- soil temperature
def soil_temperature_events(inputs, results, winter, margin_weeks=DEFAULT_MARGIN_WEEKS):
    """A "measure soil temperature" task each Monday of each cold season (#180), widened by margin_weeks on either
    side so the readings watch the soil cool and warm again (#189): every season when the grower keeps gardening in
    the cold (growing.winter), else the weeks when an enabled planting is in the ground or goes in within the margin,
    naming it."""
    span = plan_span(results)
    if span is None:
        return []
    margin = datetime.timedelta(weeks=margin_weeks)
    events = []
    for season_start, season_end in cold_seasons(inputs.settings.anchor_dates, *span, margin_weeks=margin_weeks):
        for monday in mondays(season_start, season_end):
            # in the ground this week, or going in within the margin (the soil it will go into, warming)
            standing = plantings_in_ground(inputs, results, monday, monday + datetime.timedelta(days=6) + margin)
            if winter or standing:
                events.append(soil_temperature_event(monday, standing))
    return events


def plan_span(results):
    """The first and last day of the Weekly table, or None for a plan without weeks."""
    week_starts = [week["week_start"] for week in results.weekly]
    if not week_starts:
        return None
    return min(week_starts), max(week_starts) + datetime.timedelta(days=6)


def cold_seasons(anchor_dates, first_day, last_day, margin_weeks=0):
    """[(start, end)]: from margin_weeks before each first fall frost to margin_weeks after the next last spring
    frost, within the plan's span. The soil cools before the first frost and is still cold after the last one, so
    the margin covers both (#189); until garden records readings (#181), it is in weeks, not degrees. The frost
    dates come from the plan's anchors (FFF.., LSF..), so they follow the garden's own site."""
    fall = next((day for name, day in sorted(anchor_dates.items()) if name.upper().startswith("FFF") and day), None)
    spring = next((day for name, day in sorted(anchor_dates.items()) if name.upper().startswith("LSF") and day), None)
    if not fall or not spring:
        return []
    margin = datetime.timedelta(weeks=margin_weeks)
    seasons = []
    for year in range(first_day.year - 1, last_day.year + 1):
        start = same_day_in(fall, year) - margin
        end = same_day_in(spring, year + 1) + margin
        start, end = max(start, first_day), min(end, last_day)
        if start > end:
            continue
        if seasons and start <= seasons[-1][1]:            # a wide margin can join two seasons into one
            seasons[-1] = (seasons[-1][0], max(end, seasons[-1][1]))
        else:
            seasons.append((start, end))
    return seasons


def same_day_in(day, year):
    return day.replace(year=year) if not (day.month == 2 and day.day == 29) else datetime.date(year, 2, 28)


def plantings_in_ground(inputs, results, season_start, season_end):
    """The enabled plantings in a bag at some point between season_start and season_end (their short names)."""
    names = []
    for planting, calculated in zip(inputs.plantings, results.plantings):
        if number_or_zero(planting["bags_to_plant"]) <= 0 or str(planting.get("status") or "") == "done":
            continue
        in_bag, harvest_end = calculated.get("in_bag_date"), calculated.get("harvest_window_end")
        if in_bag and harvest_end and in_bag <= season_end and harvest_end >= season_start:
            names.append(short_name(planting["species_variety"]))
    return unique(names)


def mondays(first_day, last_day):
    monday = first_day - datetime.timedelta(days=first_day.weekday())
    if monday < first_day:
        monday += datetime.timedelta(days=7)
    found = []
    while monday <= last_day:
        found.append(monday)
        monday += datetime.timedelta(days=7)
    return found


def soil_temperature_event(monday, standing):
    details = [SOIL_TEMPERATURE_HOW]
    if standing:
        details.append("for %s, in the ground now" % ", ".join(standing))
    return CalendarEvent("%s-soil-temperature@garden-plan" % monday.isoformat(), monday,
                         "%s in bags and beds" % SOIL_TEMPERATURE, "\n".join(details),
                         action=SOIL_TEMPERATURE, name="in bags and beds")


def short_name(species_variety):
    """'Kale (variety TBD) — starts' -> 'Kale (variety TBD)'."""
    return species_variety.split(" — ")[0]


def uid_for(planting_key, kind):
    return "%s-%s@garden-plan" % (hashlib.sha1(planting_key.encode("utf-8")).hexdigest()[:16], kind)


# ----------------------------------------------------------------------------------------------- the file
def ics_text(events, calendar_name, stamp=None):
    """The .ics file: CRLF line ends, long lines folded, text escaped (RFC 5545)."""
    stamp = (stamp or datetime.datetime.now(datetime.timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:" + PRODUCT_ID, "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:" + escape(calendar_name)]
    for event in events:
        lines += ["BEGIN:VEVENT",
                  "UID:" + event.uid,
                  "DTSTAMP:" + stamp,
                  "DTSTART;VALUE=DATE:" + event.day.strftime("%Y%m%d"),
                  "DTEND;VALUE=DATE:" + (event.day + datetime.timedelta(days=1)).strftime("%Y%m%d"),
                  "SUMMARY:" + escape(event.summary),
                  "DESCRIPTION:" + escape(event.description),
                  "TRANSP:TRANSPARENT"]
        if event.reminder:
            lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + escape(event.summary),
                      "TRIGGER;RELATED=START:PT%dH" % REMINDER_HOUR, "END:VALARM"]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "".join(fold(line) + "\r\n" for line in lines)


def escape(text):
    return (str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n"))


def fold(line):
    """Lines longer than 75 octets continue on the next line after a space, never splitting a UTF-8 character."""
    encoded = line.encode("utf-8")
    if len(encoded) <= LINE_LIMIT:
        return line
    parts = []
    current = b""
    limit = LINE_LIMIT
    for character in line:
        piece = character.encode("utf-8")
        if len(current) + len(piece) > limit:
            parts.append(current.decode("utf-8"))
            current = b""
            limit = LINE_LIMIT - 1                  # continuation lines start with a space
        current += piece
    parts.append(current.decode("utf-8"))
    return "\r\n ".join(parts)
