"""How late each planting is (#289): a planting not yet done whose date has passed is late, and very late (red) a
third of the way into its days to harvest or more. Warn and advise, never refuse (rule 9).

@hesco, in chat, 2026-12-16 18:28: "when the planting window is past due, lets turn it into a warning. at a third or
a half way into the days_to_harvest window, it ought to go red ... We want to warn and advise, and protect folks from
disappointment of missed planting windows, with caveats about protected plantings." Q1: a third; Q3: protection is
the gardener's call, so garden states the caveat with the advice our research gathered.
"""
import dataclasses
import datetime
import textwrap

LATE = "late"
VERY_LATE = "very late"
RED_SHARE_OF_DAYS_TO_HARVEST = 1 / 3
NOT_YET_DONE = ("", "new", "planned")
START_INDOORS = "start indoors"
TRANSPLANT = "transplant"

CAVEAT = ("Cover is your call: row cover, a cold frame, a tunnel, or a sunny window for starts can stretch a window, "
          "and garden doesn't model it. Cold-hardy crops, succession sowing and cover make winter harvests; from "
          "December to February days under 10 hours bring little growth, so crops should reach size before then "
          "(UC ANR, \"The Period of Persephone\", https://ucanr.edu/node/115929; Cornell Small Farms, \"Easy Ways to "
          "Harvest More this Fall\", https://smallfarms.cornell.edu/2020/10/easy-ways-to-harvest-more-this-fall/; "
          "more in docs/ag_science/winter.md).")


@dataclasses.dataclass
class Lateness:
    """One planting's lateness, for any client: the terminal, the report, a GUI."""
    variety: str
    planting_id: str
    row_type: str
    # when its step should have happened
    due_date: datetime.date
    days_late: int
    days_to_harvest: int
    # LATE or VERY_LATE
    grade: str
    # the variety's next planting date still ahead
    next_window: datetime.date = None
    # that planting's id; None when it is this planting, a year on
    next_planting_id: str = None

    @property
    def is_red(self):
        return self.grade == VERY_LATE

    def label(self):
        """'late 12 days' or 'very late 40 days': readable without colour."""
        return "%s %d day%s" % (self.grade, self.days_late, "" if self.days_late == 1 else "s")


def grade_for(days_late, days_to_harvest):
    """LATE, or VERY_LATE once a third of its days to harvest have gone by (#289 Q1); None when not late."""
    if days_late <= 0:
        return None

    if days_to_harvest and days_late >= days_to_harvest * RED_SHARE_OF_DAYS_TO_HARVEST:
        return VERY_LATE
    return LATE


def is_done(planting):
    """Seeded, transplanted, direct-sown or further along, or with an actual planting date: never warned."""
    if planting.get("planted_date_actual"):
        return True
    return str(planting.get("status") or "").strip().lower() not in NOT_YET_DONE


def due_date(planting, calculated):
    """When this row's step happens: the indoor sowing for a start-indoors row, the move into its bag for the
    transplant row of a pair, the planting's action date otherwise."""
    row_type = str(planting.get("row_type") or "").strip().lower()
    if row_type == START_INDOORS and calculated.get("start_indoors_date"):
        return as_date(calculated["start_indoors_date"])
    if row_type == TRANSPLANT and calculated.get("transplant_date"):
        return as_date(calculated["transplant_date"])
    return as_date(calculated.get("action_date"))


def as_date(value):
    """A date from the model (a date) or its cache (ISO text); None stays None."""
    if value is None or isinstance(value, datetime.date):
        return value
    return datetime.date.fromisoformat(str(value)[:10])


def is_indoor_sowing(planting):
    return str(planting.get("row_type") or "").strip().lower() == START_INDOORS


def planting_lateness(planting, calculated, today, next_dates=None):
    """The Lateness of one planting, or None when it isn't late (or is done, or has no date)."""
    if is_done(planting):
        return None

    due = due_date(planting, calculated)
    if due is None:
        return None

    days_late = (today - due).days
    days_to_harvest = int(calculated.get("days_to_harvest") or 0)
    grade = grade_for(days_late, days_to_harvest)
    if grade is None:
        return None

    # A missed indoor sowing is rescued by starts bought for the transplant date: the transplant row, which carries
    # the harvest, is the one that turns red.
    if is_indoor_sowing(planting):
        grade = LATE

    variety = calculated.get("variety") or planting.get("species_variety")
    next_window, next_planting_id = next_window_for(variety, planting["planting_id"], due, today, next_dates or {})
    return Lateness(variety, planting["planting_id"], planting.get("row_type"), due, days_late, days_to_harvest,
                    grade, next_window, next_planting_id)


def next_window_for(variety, planting_id, due, today, next_dates):
    """The variety's next planting date still ahead: another of its plantings in the plan, else this one a year
    on. next_dates: {variety: [(date, planting_id)]}."""
    ahead = sorted((day, other) for day, other in next_dates.get(variety, [])
                   if day >= today and other != planting_id)
    if ahead:
        return ahead[0]

    a_year_on = years_after(due, 1)
    while a_year_on < today:
        a_year_on = years_after(a_year_on, 1)
    return a_year_on, None


def years_after(day, years):
    """The same day `years` later (Feb 29 becomes Feb 28)."""
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, day=28)


def plan_lateness(plantings, calculated_rows, today=None, enabled_only=True):
    """[Lateness] for every planting in the plan that is late, in plan order: plantings and calculated_rows as the
    model gives them, side by side (model.plan_inputs.read_inputs and model.calculate_from_inputs). The function a
    GUI calls (#289); enabled_only leaves out plantings at 0 bags."""
    today = today or datetime.date.today()
    next_dates = {}
    for planting, calculated in zip(plantings, calculated_rows):
        planted_on = as_date(calculated.get("action_date"))
        if planted_on is not None:
            next_dates.setdefault(calculated.get("variety"), []).append((planted_on, planting["planting_id"]))

    late = []
    for planting, calculated in zip(plantings, calculated_rows):
        if enabled_only and not (planting.get("bags_to_plant") or 0) > 0:
            continue

        lateness = planting_lateness(planting, calculated, today, next_dates)
        if lateness is not None:
            late.append(lateness)
    return late


def advice(lateness):
    """What can still be done (rule 9: advise, don't refuse), one line each."""
    if lateness.is_red:
        cost = ("a third or more of its %d days to harvest have gone by: in the open it likely won't make a harvest "
                "before the season turns" % lateness.days_to_harvest)
    elif str(lateness.row_type or "").strip().lower() == START_INDOORS:
        cost = "sow indoors now for a later transplant, or buy starts for its transplant date"
    else:
        cost = "expect a shorter or later harvest than planned"

    if lateness.next_planting_id:
        wait = "or wait for its next window, %s (%s)" % (lateness.next_window, lateness.next_planting_id)
    else:
        wait = "or wait for this window next year, %s" % lateness.next_window

    if lateness.is_red:
        now = "Plant now only under cover (row cover, a cold frame, a tunnel; not modelled)"
    else:
        now = "Plant now and accept a shorter harvest; use cover (not modelled)"
    return ["%s: %s." % (lateness.label(), cost), "%s; %s." % (now, wait)]


def summary(lateness_list):
    """One line for the report's cover and a summary: how many plantings are late, and how many very late."""
    if not lateness_list:
        return ""

    very_late = sum(1 for lateness in lateness_list if lateness.is_red)
    return ("%d planting step%s past %s date (%d very late): Appendix D marks them; plant now (under cover when very "
            "late) or wait for the next window." % (len(lateness_list), "" if len(lateness_list) == 1 else "s",
                                                    "its" if len(lateness_list) == 1 else "their", very_late))


def caveat_lines(indent="     ", width=112):
    """The caveat on cover, wrapped for a terminal."""
    return textwrap.wrap(CAVEAT, width=width, initial_indent=indent, subsequent_indent=indent,
                         break_long_words=False, break_on_hyphens=False)
