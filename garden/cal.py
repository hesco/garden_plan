"""`garden cal [-o FILE] [--with-harvest | --harvest-only] [--each] [--from YYYY-MM-DD]`: the plan as a calendar (.ics).

Import the file into any calendar app (GNOME Calendar, Thunderbird, Google Calendar, Apple Calendar, Outlook). By
default, one event a week, on its Monday, for the weeks with something to plant: what to start indoors, transplant
or sow that week, each with its own date, and a reminder at 8 in the morning. --each gives one event per task instead
(or `garden config set calendar.events each`). Harvests are left out unless asked for: --with-harvest adds when each
harvest begins, --harvest-only gives only those (for whoever preserves the food). Re-importing a newer file updates
the events instead of duplicating them. Default file: DATA/local/out/garden_plan_YEAR.ics."""
import argparse
import datetime
import os

from . import calendar_ics, config, db, paths, sheet
from .cli import OK, NOTHING
from .db import GardenError

TARGET, NAME, HELP = "cal", None, "the plan's planting actions as a calendar file (.ics)"


def add_arguments(parser):
    parser.add_argument("-o", "--output", metavar="FILE", help="default DATA/local/out/garden_plan_YEAR.ics")
    harvest = parser.add_mutually_exclusive_group()
    harvest.add_argument("--with-harvest", action="store_true", help="also when each harvest begins")
    harvest.add_argument("--harvest-only", action="store_true", help="only when each harvest begins")
    harvest.add_argument("--no-harvest", action="store_true", help=argparse.SUPPRESS)   # the default since #85
    parser.add_argument("--each", action="store_true",
                        help="one event per task instead of one per week (garden.toml: calendar.events = \"each\")")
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
        harvest = "with" if a.with_harvest else ("only" if a.harvest_only else "no")
        events = calendar_ics.calendar_events(connection, harvest=harvest, since=since)
        workbook = sheet.default_out(root, connection)
    finally:
        connection.close()
    if not events:
        out.info("No events: no planting is enabled (bags_to_plant above 0)%s." % (" after %s" % since if since else ""))
        return NOTHING

    path = os.path.abspath(a.output or os.path.splitext(workbook)[0] + ".ics")
    name = os.path.splitext(os.path.basename(path))[0].replace("_", " ")
    tasks = len(events)
    if not (a.each or events_setting(root) == calendar_ics.EACH):
        events = calendar_ics.weekly_events(events, name)
    if a.dry_run:
        out.info("Would write %d event(s) to %s." % (len(events), path))
        return OK
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as calendar_file:
        calendar_file.write(calendar_ics.ics_text(events, name))
    grouped = " (%d task(s), one event per week with any)" % tasks if len(events) != tasks else ""
    out.info("Wrote %d event(s)%s, %s to %s, to %s" % (len(events), grouped, events[0].day, events[-1].day, path))
    out.info("Import it into your calendar app; importing a newer file updates the events.")
    return OK


def events_setting(data_folder):
    """calendar.events from the garden's garden.toml: weekly (the default) or each."""
    workspace = paths._ws_of(data_folder)
    settings = config.read(os.path.join(workspace, paths.CONFIG_NAME)) if workspace else {}
    return config.get(settings, "calendar.events") or calendar_ics.WEEKLY
