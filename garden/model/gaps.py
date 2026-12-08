"""Hungry gaps (#119): the weeks when nothing in the plan is ready to eat, and the plantings not yet in it that would
fill them.

A gap week is a Budget week whose harvest check is GAP: no enabled food crop is in its harvest window (budget.py).
Consecutive gap weeks make a run. For each run, the candidates are the plan's disabled plantings (bags_to_plant 0) of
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
    first_week: datetime.date          # Monday of the first gap week
    last_week: datetime.date           # Monday of the last gap week
    weeks: int
    candidates: list                   # [Candidate], most food in the gap first
    uncovered_weeks: list = dataclasses.field(default_factory=list)   # Mondays no candidate harvests in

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


def hungry_gaps(inputs, results, today=None, target_lb_per_week=None):
    """[GapRun] for the Budget's gap weeks, each with its candidates."""
    today = today or datetime.date.today()
    runs = gap_runs([week["week_start"] for week in results.budget["weeks"] if week["harvest_check"] == "GAP"])

    for run in runs:
        run.candidates = candidates_for(run, inputs.plantings, results.plantings, today, target_lb_per_week)
        run.uncovered_weeks = weeks_no_candidate_covers(run)
    return runs


def weeks_no_candidate_covers(run):
    """The run's Mondays no candidate is in harvest on (the Budget's rule): nothing in the plan can fill them."""
    return [week_start for week_start in run_mondays(run)
            if not any(harvests_on(dataclasses.asdict(candidate), week_start) for candidate in run.candidates)]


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


def candidates_for(run, plantings, calculated_rows, today, target_lb_per_week):
    """The disabled food-crop plantings that would harvest during the run, most food in the gap first."""
    candidates = []
    for planting, calculated in zip(plantings, calculated_rows):
        if not is_disabled_food_planting(planting, calculated):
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
            too_late=bool(calculated["action_date"]) and calculated["action_date"] < today))

    return sorted(candidates, key=lambda candidate: (candidate.too_late, -candidate.pounds_per_bag_in_gap,
                                                     candidate.variety))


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
