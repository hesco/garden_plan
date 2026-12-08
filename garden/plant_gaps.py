"""`garden plant gaps`: the hungry gaps and lean weeks in your plan, and the plantings that would fill them (#119).

A gap is a run of weeks in which no enabled food crop is in harvest (the Budget's GAP weeks). A lean run harvests
something, but less than --lean-below (default 0.5) of the plan's average week. For each run: the
plantings in your plan that are disabled (0 bags) but would harvest during it, with an estimate of one bag's food in
the gap and, with --target-lb-per-week, the bags it takes to eat that much each week; then the weeks nothing in your
templates can fill. Estimates come from the varieties' yield facts (rule 8)."""
import datetime

from . import db, model
from .cli import OK, NOTHING
from .model import gaps, inputs as plan_inputs

TARGET, NAME, HELP = "plant", "gaps", "weeks with little or nothing to eat, and the plantings that would fill them"
SHOWN = 5                              # candidates printed per run without --all


def add_arguments(parser):
    parser.add_argument("--target-lb-per-week", type=float, metavar="LB",
                        help="how much food you want each week: shows the bags each candidate needs for it")
    parser.add_argument("--date", metavar="YYYY-MM-DD", help="as if today were this date (sowing dates before it "
                                                                "are too late this year)")
    parser.add_argument("--lean-below", type=float, default=gaps.LEAN_SHARE, metavar="SHARE",
                        help="a week is lean below this share of the average week's harvest (default 0.5; 0: gaps only)")
    parser.add_argument("--all", action="store_true", help="every candidate, not the best %d per run" % SHOWN)


def gaps_for_garden(data_folder, today=None, target_lb_per_week=None, lean_share=gaps.LEAN_SHARE):
    """([GapRun], average harvest week in lb) for the garden's plan: the importable endpoint for the API and GUI."""
    connection = db.connect(data_folder, readonly=True)
    try:
        inputs = plan_inputs.read_inputs(connection)
    finally:
        connection.close()
    results = model.calculate_from_inputs(inputs)
    return (gaps.hungry_gaps(inputs, results, today, target_lb_per_week, lean_share),
            gaps.average_harvest_week(results.budget["weeks"]))


def run(args, out):
    today = datetime.date.fromisoformat(args.date) if args.date else datetime.date.today()
    runs, average = gaps_for_garden(db.data_dir(args.data_dir), today, args.target_lb_per_week, args.lean_below)
    if not runs:
        out.info("No hungry gaps or lean weeks: the plan harvests at least %g of an average week every week."
                 % args.lean_below)
        return NOTHING

    gap_weeks = sum(run.weeks for run in runs if run.kind == "gap")
    lean_weeks = sum(run.weeks for run in runs if run.kind == "lean")
    out.info("Hungry gaps: %d week(s) with no enabled food crop in harvest; %d lean week(s) below %.1f lb (%g of the "
             "average week, %.1f lb). Pounds are estimates at one bag."
             % (gap_weeks, lean_weeks, average * args.lean_below, args.lean_below, average))
    for gap in runs:
        out.info("")
        kind = ("lean, %.1f lb short of the line in all" % gap.pounds_short if gap.kind == "lean"
                else "nothing to eat")
        out.info("%s to %s (%d week%s, %s)" % (gap.first_week, gap.last_day, gap.weeks,
                                              "" if gap.weeks == 1 else "s", kind))
        print_candidates(out, gap, args.target_lb_per_week, None if args.all else SHOWN)
        if gap.uncovered_weeks:
            out.info("  nothing in your templates harvests in %d of these weeks: %s"
                     % (len(gap.uncovered_weeks), gaps.week_ranges(gap.uncovered_weeks)))
            out.info("  crops that could: `garden learn about` a topic, or new templates (garden plant templates)")
    return OK


def print_candidates(out, gap, target_lb_per_week, limit=None):
    if not gap.candidates:
        out.info("  no disabled planting in your plan harvests in it")
        return
    for candidate in gap.candidates[:limit]:
        timing = ("its date, %s, has passed: next year's plan" % candidate.action_date if candidate.too_late
                  else "sow or plant by %s" % candidate.action_date)
        bags = (", %d bag(s) for %g lb/week" % (candidate.bags_for_target, target_lb_per_week)
                if candidate.bags_for_target else "")
        if gap.kind == "lean":
            covered = "in harvest %d of these week(s)" % candidate.gap_weeks_covered
        elif candidate.gap_weeks_covered:
            covered = "covers %d gap week(s)" % candidate.gap_weeks_covered
        else:
            covered = "starts mid-week, so the Budget still counts the week as a gap"
        where = "in these weeks" if gap.kind == "lean" else "in the gap"
        out.info("  - %s (%s #%s): %s; harvest %s to %s; %s, ~%.1f lb/bag %s, %.2f lb/bag/week%s"
                 % (candidate.variety, candidate.row_type, candidate.planting_number, timing,
                    candidate.first_harvest_date, candidate.harvest_window_end, covered,
                    candidate.pounds_per_bag_in_gap, where, candidate.pounds_per_bag_per_week, bags))
        if not candidate.too_late:
            out.info("      garden plant bags '%s' %d --number %s"
                     % (candidate.planting_id, candidate.bags_for_target or 1, candidate.planting_number))
    if limit and len(gap.candidates) > limit:
        out.info("  … and %d more (--all)" % (len(gap.candidates) - limit))
