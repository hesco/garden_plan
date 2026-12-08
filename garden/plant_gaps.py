"""`garden plant gaps`: the hungry gaps and lean weeks in your plan, and the plantings that would fill them (#119).

A gap is a run of weeks in which no enabled food crop is in harvest (the Budget's GAP weeks). A lean run harvests
something, but less than --lean-below (default 0.5) of the plan's average week. For each run: the
plantings in your plan that are disabled (0 bags) but would harvest during it, with an estimate of one bag's food in
the gap and, with --target-lb-per-week, the bags it takes to eat that much each week; then the weeks nothing in your
templates can fill. Estimates come from the varieties' yield facts (rule 8)."""
import datetime
import os

from . import config, db, model, paths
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
    parser.add_argument("--need-lb-per-week", type=float, metavar="LB",
                        help="what your household needs each week: weeks below it are lean (default: "
                             "growing.need_lb_per_week from garden init, else a share of the average week)")
    parser.add_argument("--all", action="store_true", help="every candidate, not the best %d per run" % SHOWN)


def configured_need(data_folder):
    """growing.need_lb_per_week from the garden's garden.toml, or None."""
    workspace = paths._ws_of(data_folder)
    if not workspace:
        return None
    try:
        return config.need_lb_per_week(config.read(os.path.join(workspace, paths.CONFIG_NAME)))
    except (OSError, ValueError):
        return None


def gaps_for_garden(data_folder, today=None, target_lb_per_week=None, lean_share=gaps.LEAN_SHARE,
                    need_lb_per_week=None):
    """([GapRun], average harvest week in lb, the need used or None) for the garden's plan: the importable endpoint
    for the API and GUI. The need defaults to the garden's growing.need_lb_per_week."""
    need_lb_per_week = need_lb_per_week or configured_need(data_folder)
    connection = db.connect(data_folder, readonly=True)
    try:
        inputs = plan_inputs.read_inputs(connection)
    finally:
        connection.close()
    results = model.calculate_from_inputs(inputs)
    return (gaps.hungry_gaps(inputs, results, today, target_lb_per_week, lean_share, need_lb_per_week),
            gaps.average_harvest_week(results.budget["weeks"]), need_lb_per_week)


def run(args, out):
    today = datetime.date.fromisoformat(args.date) if args.date else datetime.date.today()
    runs, average, need = gaps_for_garden(db.data_dir(args.data_dir), today, args.target_lb_per_week,
                                          args.lean_below, args.need_lb_per_week)
    line = need if need else average * args.lean_below
    line_text = ("%.1f lb, what you need each week" % need if need
                 else "%.1f lb (%g of the average producing week, %.1f lb)" % (line, args.lean_below, average))
    if not runs:
        out.info("No hungry gaps or lean weeks: the plan harvests at least %s every week." % line_text)
        return NOTHING

    gap_weeks = sum(run.weeks for run in runs if run.kind == "gap")
    lean_weeks = sum(run.weeks for run in runs if run.kind == "lean")
    out.info("Hungry gaps: %d week(s) with no enabled food crop in harvest; %d lean week(s) below %s. Pounds are "
             "estimates at one bag." % (gap_weeks, lean_weeks, line_text))
    print_act_soon(out, runs, args.target_lb_per_week or need)
    for gap in runs:
        out.info("")
        kind = ("lean, %.1f lb short of the line in all" % gap.pounds_short if gap.kind == "lean"
                else "nothing to eat")
        out.info("%s to %s (%d week%s, %s)" % (gap.first_week, gap.last_day, gap.weeks,
                                              "" if gap.weeks == 1 else "s", kind))
        print_candidates(out, gap, args.target_lb_per_week or need, None if args.all else SHOWN)
        if gap.uncovered_weeks:
            out.info("  nothing in your templates harvests in %d of these weeks: %s"
                     % (len(gap.uncovered_weeks), gaps.week_ranges(gap.uncovered_weeks)))
            out.info("  crops that could: `garden learn about` a topic, or new templates (garden plant templates)")
    return OK


def print_act_soon(out, runs, target):
    """The shortfalls that can still be prevented, soonest deadline first: sowing usually has to happen two to four
    months before the lean weeks it feeds (#98 decision 7)."""
    soon = gaps.act_soon(runs)
    if not soon:
        return
    out.info("")
    out.info("Act soon (sowing or planting dates in the next %d weeks):" % (gaps.ACT_SOON_DAYS // gaps.DAYS_PER_WEEK))
    for run, candidate in soon[:SHOWN]:
        out.info("  - by %s (%d days): %s (%s #%s) for the %s from %s%s"
                 % (candidate.action_date, candidate.days_to_act, candidate.variety, candidate.row_type,
                    candidate.planting_number, "gap" if run.kind == "gap" else "lean weeks", run.first_week,
                    ", %s to cover the need on its own" % amount_text(candidate.amount_for_target, candidate.unit)
                    if candidate.amount_for_target else ""))


UNIT_LABELS = {"bag": "bag", "sq_ft": "sq ft", "row_ft": "ft of row", "plants": "plant"}
UNIT_PLURALS = {"bag": "bag(s)", "sq_ft": "sq ft", "row_ft": "ft of row", "plants": "plant(s)"}


def amount_text(amount, unit):
    """'3 bag(s)', '12 sq ft', '6 ft of row', '4 plant(s)': an amount in the planting's own unit (#7)."""
    return "%d %s" % (amount, UNIT_PLURALS.get(unit, unit))


def print_candidates(out, gap, target_lb_per_week, limit=None):
    if not gap.candidates:
        out.info("  no disabled planting in your plan harvests in it")
        return
    for candidate in gap.candidates[:limit]:
        timing = ("its date, %s, has passed: next year's plan" % candidate.action_date if candidate.too_late
                  else "sow or plant by %s" % candidate.action_date)
        amount = (", %s to give %g lb/week on its own"
                  % (amount_text(candidate.amount_for_target, candidate.unit), target_lb_per_week)
                  if candidate.amount_for_target else "")
        if gap.kind == "lean":
            covered = "in harvest %d of these week(s)" % candidate.gap_weeks_covered
        elif candidate.gap_weeks_covered:
            covered = "covers %d gap week(s)" % candidate.gap_weeks_covered
        else:
            covered = "starts mid-week, so the Budget still counts the week as a gap"
        where = "in these weeks" if gap.kind == "lean" else "in the gap"
        per = UNIT_LABELS.get(candidate.unit, candidate.unit)
        out.info("  - %s (%s #%s): %s; harvest %s to %s; %s, ~%.1f lb/%s %s, %.2f lb/%s/week%s"
                 % (candidate.variety, candidate.row_type, candidate.planting_number, timing,
                    candidate.first_harvest_date, candidate.harvest_window_end, covered,
                    candidate.pounds_per_unit_in_gap, per, where, candidate.pounds_per_unit_per_week, per, amount))
        if not candidate.too_late:
            out.info("      garden plant bags '%s' %d --number %s"
                     % (candidate.planting_id, candidate.amount_for_target or 1, candidate.planting_number))
    if limit and len(gap.candidates) > limit:
        out.info("  … and %d more (--all)" % (len(gap.candidates) - limit))
