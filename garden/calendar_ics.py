"""The plan as a calendar (#14, `garden cal`): an .ics file any calendar app imports (iCalendar, RFC 5545).

One all-day event per planting action of every enabled planting (start seed indoors, transplant, direct sow, plant
slips/crowns/tubers/cuttings) on its action date, and, unless left out, one on the day its harvest should begin.
Each event has a stable UID made from the planting's key, so importing a newer file updates events instead of
duplicating them. Dates come from garden.model (they include the winter slowdown and any planted_date_actual).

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


@dataclasses.dataclass
class CalendarEvent:
    uid: str
    day: datetime.date
    summary: str
    description: str


def calendar_events(connection, include_harvest=True, since=None):
    """[CalendarEvent] for the enabled plantings, by date. since: leave out events before this date."""
    inputs = plan_inputs.read_inputs(connection)
    results = model.calculate_from_inputs(inputs)
    events = []
    for planting, calculated in zip(inputs.plantings, results.plantings):
        bags = number_or_zero(planting["bags_to_plant"])
        if bags <= 0 or str(planting.get("status") or "") == "done":
            continue
        events.extend(planting_events(planting, calculated, bags, include_harvest))
    if since:
        events = [event for event in events if event.day >= since]
    return sorted(events, key=lambda event: (event.day, event.summary))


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
                                   "%s: %s" % (action, short_name(name)), "\n".join(details)))
    if include_harvest and calculated["first_harvest_date"] and planting["row_type"] != "start indoors":
        window_end = calculated["harvest_window_end"]
        description = "Harvest window %s to %s" % (calculated["first_harvest_date"].isoformat(),
                                                   window_end.isoformat() if window_end else "?")
        found.append(CalendarEvent(uid_for(key, "harvest"), calculated["first_harvest_date"],
                                   "Harvest begins: %s" % short_name(name), description))
    return found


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
                  "TRANSP:TRANSPARENT",
                  "END:VEVENT"]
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
