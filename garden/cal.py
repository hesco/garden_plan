"""`garden cal [-o FILE] [--no-harvest] [--from YYYY-MM-DD]`: the plan's planting actions as a calendar (.ics).

Import the file into any calendar app (GNOME Calendar, Thunderbird, Google Calendar, Apple Calendar, Outlook). Every
enabled planting gets an all-day event on its action date (start seed indoors, transplant, sow, plant slips ...) and
one on the day its harvest should begin. Re-importing a newer file updates the events instead of duplicating them.
Default file: DATA/local/out/garden_plan_YEAR.ics."""
import datetime
import os

from . import calendar_ics, db, sheet
from .cli import OK, NOTHING
from .db import GardenError

TARGET, NAME, HELP = "cal", None, "the plan's planting actions as a calendar file (.ics)"


def add_arguments(parser):
    parser.add_argument("-o", "--output", metavar="FILE", help="default DATA/local/out/garden_plan_YEAR.ics")
    parser.add_argument("--no-harvest", action="store_true", help="only the planting actions, no harvest events")
    parser.add_argument("--from", dest="since", metavar="YYYY-MM-DD", help="leave out events before this date")


def run(a, out):
    root = db.data_dir(a.data_dir)
    since = None
    if a.since:
        try:
            since = datetime.date.fromisoformat(a.since)
        except ValueError:
            raise GardenError("--from must be YYYY-MM-DD")

    connection = db.connect(root, readonly=True)
    try:
        events = calendar_ics.calendar_events(connection, include_harvest=not a.no_harvest, since=since)
        workbook = sheet.default_out(root, connection)
    finally:
        connection.close()
    if not events:
        out.info("No events: no planting is enabled (bags_to_plant above 0)%s." % (" after %s" % since if since else ""))
        return NOTHING

    path = os.path.abspath(a.output or os.path.splitext(workbook)[0] + ".ics")
    name = os.path.splitext(os.path.basename(path))[0].replace("_", " ")
    if a.dry_run:
        out.info("Would write %d event(s) to %s." % (len(events), path))
        return OK
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as calendar_file:
        calendar_file.write(calendar_ics.ics_text(events, name))
    out.info("Wrote %d event(s), %s to %s, to %s" % (len(events), events[0].day, events[-1].day, path))
    out.info("Import it into your calendar app; importing a newer file updates the events.")
    return OK
