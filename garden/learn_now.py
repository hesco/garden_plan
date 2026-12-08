"""`garden learn now`: lessons for what your plan does this month and next (#106).

For each month: the varieties with a sowing, transplanting or planting date in it, and the library's resources for
them (a variety's own, its crop's, its plant family's), plus anything filed under that month."""
import datetime

from . import db, learning
from .cli import OK

TARGET, NAME, HELP = "learn", "now", "lessons for what your plan does this month and next"


def add_arguments(parser):
    parser.add_argument("--date", metavar="YYYY-MM-DD", help="as if today were this date (default: today)")


def run(args, out):
    today = datetime.date.fromisoformat(args.date) if args.date else None
    for month in learning.lessons_now(db.data_dir(args.data_dir), today):
        out.info("%s" % month.month_name)
        if month.plan_actions:
            out.info("  your plan: " + ", ".join("%s (%s)" % (variety, day) for variety, day in month.plan_actions))
        else:
            out.info("  your plan: nothing to sow or plant")
        print_lessons(out, month.lessons, "  ")
        out.info("")
    return OK


def print_lessons(out, lessons, indent=""):
    if not lessons:
        out.info(indent + "no lessons in the library for this yet (garden learn add URL ...)")
        return
    for lesson in lessons:
        resource = lesson.resource
        length = " (%s min)" % resource.length_minutes if resource.length_minutes else ""
        out.info("%s- %s%s, %s" % (indent, resource.title, length, resource.source or "source not recorded"))
        out.info("%s  %s" % (indent, resource.url))
        out.info("%s  %s  [%s]" % (indent, resource.description, lesson.because))
