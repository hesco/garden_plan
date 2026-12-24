"""Hungry gaps (#119): the weeks when nothing in the plan is ready to eat, the lean weeks when much less is, and the
plantings not yet in it that would fill them.

A gap week is a Budget week whose harvest check is GAP: no enabled food crop is in its harvest window (budget.py).
A lean week has a harvest, but its projected pounds are below the lean line: by default a share (half) of the plan's
average week, averaged over the weeks that harvest anything so the gaps don't drag it down (a hobby garden may not
be feeding anyone). When the grower says what the household needs each week (growing.need_lb_per_week, from
`garden init`), the line is that need: a 14 lb week is lean when 15 lb are needed (maintainer, #98 decision 7).
Consecutive weeks of the same kind make a run. Preventing a shortfall means sowing two to four months ahead, so each
candidate says how many days are left to act. For each run, the candidates are the plan's disabled plantings (bags_to_plant 0) of
food crops whose harvest window overlaps it. Their pounds are what one bag would give in those weeks, the same "if
enabled at one bag" figure as the greyed harvest charts on the report's variety pages: each planting's yield spread
evenly over its harvest window. These are estimates from the varieties' yield facts (rule 8).
"""
import dataclasses
import datetime
import math

from .numbers import number_or_zero

START_INDOORS = "start indoors"          # the indoor half of a pair: its transplant row carries the harvest
DAYS_PER_WEEK = 7


@dataclasses.dataclass
class GapRun:
    first_week: datetime.date          # Monday of the first week of the run
    last_week: datetime.date           # Monday of the last gap week
    weeks: int
    candidates: list                   # [Candidate], most food in the gap first
    uncovered_weeks: list = dataclasses.field(default_factory=list)   # Mondays no candidate harvests in
    kind: str = "gap"                  # "gap": nothing to eat; "lean": less than the lean share of an average week
    pounds_short: float = 0.0          # lean runs: pounds below the lean line, summed over the run

    @property
    def last_day(self):
        return self.last_week + datetime.timedelta(days=DAYS_PER_WEEK - 1)


@dataclasses.dataclass
class Candidate:
    variety: str
    planting_id: str
    planting_number: int
    row_type: str
    action_date: datetime.date         # when it must be sown or planted
    first_harvest_date: datetime.date
    harvest_window_end: datetime.date
    gap_weeks_covered: int
    pounds_per_bag_in_gap: float       # estimate: one bag's pounds that fall inside the gap run
    pounds_per_bag_per_week: float     # estimate: one bag's harvest rate while it is in harvest
    bags_for_target: int               # bags to reach the target pounds per week (None without a target)
    too_late: bool                     # its sowing date is before today: next year's plan (#14 rollover)
    days_to_act: int = None            # days from today to its sowing or planting date (negative: too late)
    bags_in_plan: float = 0.0          # 0 for a switched-off planting; its bags when already in the plan
    bag_size_gal: float = None         # the variety's preferred bag size, in gallons


LEAN_SHARE = 0.5                       # a week below half the average week's harvest is lean (the maintainer's
                                       # "significantly smaller than the average"; --lean-below changes it)
ACT_SOON_DAYS = 8 * DAYS_PER_WEEK      # a sowing date within 8 weeks is "act soon"


def hungry_gaps(inputs, results, today=None, target_lb_per_week=None, lean_share=LEAN_SHARE, need_lb_per_week=None,
                include_growing=False):
    """[GapRun] for the Budget's gap weeks and the lean weeks, in date order, each with its candidates.
    need_lb_per_week: the household's weekly need; when given it is the lean line (and the default target).
    include_growing: offer the plantings already in the plan too, while their date is ahead (the window, #354)."""
    today = today or datetime.date.today()
    weeks = results.budget["weeks"]
    target_lb_per_week = target_lb_per_week or need_lb_per_week
    runs = gap_runs([week["week_start"] for week in weeks if week["harvest_check"] == "GAP"])
    runs += lean_runs(weeks, lean_share, need_lb_per_week)
    runs.sort(key=lambda run: run.first_week)

    for run in runs:
        run.candidates = candidates_for(run, inputs.plantings, results.plantings, today, target_lb_per_week,
                                        include_growing)
        run.uncovered_weeks = weeks_no_candidate_covers(run)
    return runs


def weeks_no_candidate_covers(run):
    """The run's Mondays no candidate is in harvest on (the Budget's rule): nothing in the plan can fill them."""
    return [week_start for week_start in run_mondays(run)
            if not any(harvests_on(dataclasses.asdict(candidate), week_start) for candidate in run.candidates)]


def average_harvest_week(weeks):
    """The plan's average weekly harvest (lb), over the weeks that harvest anything."""
    harvests = [week["projected_harvest_lb"] for week in weeks if week["projected_harvest_lb"] > 0]
    return sum(harvests) / len(harvests) if harvests else 0.0


def hunger_threshold(average_week_lb, need_lb_per_week=None, lean_share=LEAN_SHARE):
    """How a plan tells a hungry or lean week (#354): the household's weekly need when it's set
    (growing.need_lb_per_week), else half the average harvest week. The window and the report both say it."""
    average_week_lb = average_week_lb or 0.0
    if need_lb_per_week:
        return {"source": "setting", "need_lb_per_week": need_lb_per_week, "lean_line_lb": need_lb_per_week,
                "average_week_lb": average_week_lb, "lean_share": None}
    return {"source": "formula", "need_lb_per_week": None, "lean_line_lb": average_week_lb * lean_share,
            "average_week_lb": average_week_lb, "lean_share": lean_share}


def hunger_threshold_sentence(threshold):
    """The threshold in words, the same in the window and the report."""
    if threshold["source"] == "setting":
        return ("Hunger threshold: %g lb a week, your household's weekly need. A week with nothing to harvest is "
                "hungry; a week under %g lb is lean." % (threshold["need_lb_per_week"], threshold["need_lb_per_week"]))
    return ("Hunger threshold: not set. Until it is, a week with nothing to harvest is hungry, and a week under half "
            "the average harvest week is lean: half of %.1f lb, so %.1f lb for this plan."
            % (threshold["average_week_lb"], threshold["lean_line_lb"]))


def lean_line(weeks, lean_share=LEAN_SHARE, need_lb_per_week=None):
    """The household's weekly need when known, else a share of the average producing week."""
    return need_lb_per_week if need_lb_per_week else average_harvest_week(weeks) * lean_share


def lean_runs(weeks, lean_share=LEAN_SHARE, need_lb_per_week=None):
    """Runs of weeks with a harvest below the lean line (gap weeks are gaps, not lean). Each run carries how many
    pounds it falls short of the line."""
    line = lean_line(weeks, lean_share, need_lb_per_week)
    lean_weeks = {week["week_start"]: week for week in weeks
                  if week["harvest_check"] != "GAP" and 0 < week["projected_harvest_lb"] < line}
    runs = gap_runs(list(lean_weeks))
    for run in runs:
        run.kind = "lean"
        run.pounds_short = round(sum(line - lean_weeks[monday]["projected_harvest_lb"] for monday in run_mondays(run)), 1)
    return runs


def gap_runs(gap_week_starts):
    """Consecutive Mondays merged into runs."""
    runs = []
    for week_start in sorted(gap_week_starts):
        if runs and week_start - runs[-1].last_week == datetime.timedelta(days=DAYS_PER_WEEK):
            runs[-1].last_week = week_start
            runs[-1].weeks += 1
        else:
            runs.append(GapRun(week_start, week_start, 1, []))
    return runs


def candidates_for(run, plantings, calculated_rows, today, target_lb_per_week, include_growing=False):
    """The disabled food-crop plantings that would harvest during the run, most food in the gap first; with
    include_growing, the ones already in the plan too, while their date is still ahead (@hesco, in chat, 2026-12-23
    06:43: "folks might prefer to grow and eat more of what they have already added to the plan")."""
    candidates = []
    for planting, calculated in zip(plantings, calculated_rows):
        growing = include_growing and is_growing_food_planting(planting, calculated, today)
        if not growing and not is_disabled_food_planting(planting, calculated):
            continue

        pounds_in_gap = one_bag_pounds_between(calculated, run.first_week, run.last_day)
        if pounds_in_gap <= 0:
            continue

        rate = one_bag_pounds_per_week(calculated)
        candidates.append(Candidate(
            variety=calculated["variety"],
            planting_id=planting["planting_id"],
            planting_number=planting["planting_number"],
            row_type=planting["row_type"],
            action_date=calculated["action_date"],
            first_harvest_date=calculated["first_harvest_date"],
            harvest_window_end=calculated["harvest_window_end"],
            gap_weeks_covered=gap_weeks_covered(calculated, run),
            pounds_per_bag_in_gap=round(pounds_in_gap, 1),
            pounds_per_bag_per_week=round(rate, 2),
            bags_for_target=bags_for(target_lb_per_week, rate),
            too_late=bool(calculated["action_date"]) and calculated["action_date"] < today,
            bags_in_plan=number_or_zero(planting["bags_to_plant"]),
            bag_size_gal=calculated.get("bag_size_preferred_gal") or None,
            days_to_act=(calculated["action_date"] - today).days if calculated["action_date"] else None))

    return sorted(candidates, key=lambda candidate: (candidate.too_late, -candidate.pounds_per_bag_in_gap,
                                                     candidate.variety))


def is_growing_food_planting(planting, calculated, today):
    """A food-crop planting already in the plan whose date is still ahead, so more of it can still be planted."""
    return (number_or_zero(planting["bags_to_plant"]) > 0
            and planting["row_type"] != START_INDOORS
            and calculated["food_crop"] == "yes"
            and calculated["first_harvest_date"] is not None
            and calculated["harvest_window_end"] is not None
            and bool(calculated["action_date"]) and calculated["action_date"] >= today)


def is_disabled_food_planting(planting, calculated):
    return (number_or_zero(planting["bags_to_plant"]) == 0
            and planting["row_type"] != START_INDOORS
            and calculated["food_crop"] == "yes"
            and calculated["first_harvest_date"] is not None
            and calculated["harvest_window_end"] is not None)


def one_bag_pounds(calculated):
    return number_or_zero(calculated["plants_per_bag"]) * number_or_zero(calculated["est_yield_lb_per_plant"])


def harvest_window_days(calculated):
    return (calculated["harvest_window_end"] - calculated["first_harvest_date"]).days + 1


def one_bag_pounds_between(calculated, first_day, last_day):
    """One bag's yield spread evenly over its harvest window, the part that falls between first_day and last_day."""
    overlap_start = max(calculated["first_harvest_date"], first_day)
    overlap_end = min(calculated["harvest_window_end"], last_day)
    overlap_days = (overlap_end - overlap_start).days + 1
    if overlap_days <= 0:
        return 0.0
    return one_bag_pounds(calculated) / harvest_window_days(calculated) * overlap_days


def one_bag_pounds_per_week(calculated):
    return one_bag_pounds(calculated) / harvest_window_days(calculated) * DAYS_PER_WEEK


def gap_weeks_covered(calculated, run):
    """Gap weeks of the run the planting would take off the Budget's count. The Budget counts a week as in harvest
    when the harvest window includes its Monday (budget.budget_week), so a harvest that starts mid-week feeds you in
    that week (its pounds count) but leaves the week a gap on the Budget."""
    return sum(1 for week_start in run_mondays(run) if harvests_on(calculated, week_start))


def harvests_on(row, day):
    return row["first_harvest_date"] <= day <= row["harvest_window_end"]


def run_mondays(run):
    return [run.first_week + datetime.timedelta(weeks=week_number) for week_number in range(run.weeks)]


def bags_for(target_lb_per_week, pounds_per_bag_per_week):
    """Whole bags to reach the target while the planting is in harvest; None without a target or a yield."""
    if not target_lb_per_week or pounds_per_bag_per_week <= 0:
        return None
    return max(1, math.ceil(target_lb_per_week / pounds_per_bag_per_week))


def week_ranges(mondays):
    """'2026-11-30 to 2026-12-14, 2027-01-04' for consecutive Mondays."""
    ranges = []
    for monday in mondays:
        if ranges and monday - ranges[-1][1] == datetime.timedelta(days=7):
            ranges[-1][1] = monday
        else:
            ranges.append([monday, monday])
    return ", ".join(str(first) if first == last else "%s to %s" % (first, last) for first, last in ranges)


def act_soon(runs):
    """[(run, candidate)] whose sowing or planting date is within ACT_SOON_DAYS: the shortfalls that can still be
    prevented, soonest deadline first."""
    soon = [(run, candidate) for run in runs for candidate in run.candidates
            if candidate.days_to_act is not None and 0 <= candidate.days_to_act <= ACT_SOON_DAYS]
    return sorted(soon, key=lambda pair: (pair[1].days_to_act, pair[0].first_week))
