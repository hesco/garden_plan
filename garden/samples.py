"""Sample gardens (#277): a garden made in one step from a mix the project curates, so a new gardener can see what
planting a season (or a perennial bed) might mean before planning their own.

The mixes are in data/samples/feed_me/KIND.csv, grouped by the question they answer ("when will this feed me?",
@hesco, #278, 2026-12-16): one row per planting window (crop, anchor, start method, why), each a window of
data/templates/planting_templates.csv, enabled at one bag. `garden gardens sample` prints what this
module returns; the API (#101) and a GUI (#25) can call make_sample() the same way.
"""
import csv
import dataclasses
import datetime
import os
import shutil

from . import codes, config, db, gardens, lateness, model, paths, plant, workspace
from .db import GardenError

SAMPLES_FOLDER = os.path.join("samples", "feed_me")
GROUP = "feed_me"

KINDS = ["spring", "summer", "fall", "winter", "four-season", "perennial-only"]

ALIASES = {
    "autumn": "fall",
    "four season": "four-season",
    "four_season": "four-season",
    "fourseason": "four-season",
    "all-year": "four-season",
    "perennial": "perennial-only",
    "perennials": "perennial-only",
    "perennial only": "perennial-only",
    "perennial_only": "perennial-only",
    "perrinnial-only": "perennial-only",
}

# What each mix is for, in the words the prompt and the summary use.
PURPOSE = {
    "spring": "harvests between the spring equinox and the summer solstice",
    "summer": "harvests between the summer solstice and the fall equinox",
    "fall": "harvests between the fall equinox and the winter solstice",
    "winter": "harvests between the winter solstice and the spring equinox",
    "four-season": "something to harvest in every season of the plan year",
    "perennial-only": "perennials only: planted once, harvested for years",
}

# The season each mix aims at, as (month, day) to (month, day): from the 21st of March, June, September and December
# (the equinoxes and solstices, near enough) to the day before the next (@hesco, 2026-12-16). Winter crosses the year.
SEASON_DAYS = {
    "spring": ((3, 21), (6, 20)),
    "summer": ((6, 21), (9, 20)),
    "fall": ((9, 21), (12, 20)),
    "winter": ((12, 21), (3, 20)),
}

SAMPLE_PREFIX = "Sample: "

# A crop feeds a season if at least this many days of its harvest fall in it: a planting that ripens on the
# season's last two days doesn't feed it.
MIN_DAYS_IN_SEASON = 7


@dataclasses.dataclass
class SamplePlanting:
    """One planting of a sample garden, as made: what the summary prints and the API returns."""
    crop: str
    window: str
    why: str
    perennial: bool
    action_date: datetime.date = None
    first_harvest_date: datetime.date = None
    harvest_window_end: datetime.date = None
    started_on: datetime.date = None
    planting_id: str = None
    code: str = None
    harvest_lb: float = None
    harvest_lb_in_season: float = None
    # a lateness.Lateness when its planting date has passed (#289): kept and warned when late, too late when red
    lateness: object = None


def kind_and_year(text):
    """(kind, year or None) for what the gardener typed: "winter", "feed_me/winter/2028", "winter/2028"."""
    typed = str(text or "").strip().lower().rstrip("/")
    year = None
    head, _, last = typed.rpartition("/")
    if head and last.isdigit() and len(last) == 4:
        typed, year = head, int(last)
    return kind_name(typed), year


def kind_name(text):
    """The sample's canonical name for what the gardener typed. GardenError for one we don't have."""
    typed = " ".join(str(text or "").strip().lower().split())
    for group in (GROUP, "feed-me", "feed me"):
        if typed.startswith(group + "/"):
            typed = typed[len(group) + 1:]
    kind = ALIASES.get(typed, typed)
    if kind not in KINDS:
        raise GardenError("there is no %r sample: choose one of %s" % (text, ", ".join(KINDS)))
    return kind


def curated(kind, data_folder=None):
    """The curated rows of one sample: [{"crop", "anchor", "start_method", "why"}], in file order."""
    path = os.path.join(data_folder or paths.shipped_data(), SAMPLES_FOLDER, kind + ".csv")
    with open(path, newline="", encoding="utf-8") as samples_file:
        return list(csv.DictReader(samples_file))


def season_between(kind, year):
    """[(first day, last day)] of one season: spring, summer or fall of `year`, or winter `year`, the one whose
    January falls in `year` (winter 2028 is December 21, 2027 to March 20, 2028); [] for four-season and
    perennial-only."""
    if kind not in SEASON_DAYS:
        return []
    (first_month, first_day), (last_month, last_day) = SEASON_DAYS[kind]
    first_year = year - 1 if kind == "winter" else year
    return [(datetime.date(first_year, first_month, first_day), datetime.date(year, last_month, last_day))]


def coming_season_year(kind, today=None):
    """The year of the next `kind` season that hasn't started: by default a sample is for the season coming up, not
    the one after it (@hesco, 2026-12-16: "This report should not report on NEXT winter, unless explicitly
    requested"). A season already under way is past planting for; name its year to see it anyway."""
    today = today or datetime.date.today()
    for year in (today.year, today.year + 1, today.year + 2):
        if season_between(kind, year)[0][0] >= today:
            return year


def season_under_way(kind, today=None):
    """The year of the `kind` season today falls in, if it has begun and not ended; else None. Then "winter" could
    mean this one or the next, and the command asks (the API takes `year`, or the next one by default)."""
    today = today or datetime.date.today()
    for year in (today.year, today.year + 1):
        if kind in SEASON_DAYS:
            first, last = season_between(kind, year)[0]
            if first <= today <= last:
                return year
    return None


def later_winter_start(kind, season, today):
    """The plan's start (its NOW anchor) for a winter after the coming one, or None to keep the usual start.

    A winter sample's plan is the year of the fall sowings that feed it, and its NOW anchor, where winter sowings
    go, is normally today. For a later winter that puts those sowings a year too early (#277, @hesco, 2026-12-17:
    winter 2028's greens harvesting in March 2027), so the start moves to the same day of the year before that
    winter, where today's sowings would fall then."""
    if kind != "winter" or not season:
        return None
    winter_begins = season[0][0]
    years_ahead = winter_begins.year - coming_winter_begins(today).year
    if years_ahead <= 0:
        return None
    return years_after(today, years_ahead)


def coming_winter_begins(today):
    return season_between("winter", coming_season_year("winter", today))[0][0]


def years_after(day, years):
    """The same day `years` later (February 29 becomes the 28th)."""
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, day=28)


def plan_year_for(kind, year, base_year):
    """The plan year a sample for season `kind` of `year` needs: the plan's own year for spring, summer and fall;
    for winter, the year whose fall sowings feed it, so long as that's not before the base plan year."""
    if kind == "winter":
        return max(base_year, year - 1)
    return max(base_year, year)


def season_of(day):
    """The season a day falls in, by the 21st of March, June, September and December: 'spring' ... 'winter'."""
    for kind in ("spring", "summer", "fall"):
        (first_month, first_day), (last_month, last_day) = SEASON_DAYS[kind]
        if datetime.date(day.year, first_month, first_day) <= day <= datetime.date(day.year, last_month, last_day):
            return kind
    return "winter"


def planting_seasons(plantings):
    """{season: how many plantings go in then}, in season order, for the summary's lead (#277: "eating in the fall
    means planting in the spring and summer", @hesco, 2026-12-16). A perennial started years ago is "already in"."""
    counts = {}
    for planting in plantings:
        if planting.started_on:
            season = "already in"
        elif planting.action_date:
            season = season_of(planting.action_date)
        else:
            continue
        counts[season] = counts.get(season, 0) + 1
    order = ["already in", "winter", "spring", "summer", "fall"]
    return {season: counts[season] for season in order if season in counts}


def in_planting_order(plantings):
    """The plantings by the day each goes in, earliest first (undated last)."""
    return sorted(plantings, key=lambda planting: (planting.started_on or planting.action_date or datetime.date.max))


def display_name(kind, started_years=0, year=None):
    """'Sample: fall', 'Sample: winter 2028', or 'Sample: perennial-only, started 3 years ago'."""
    name = SAMPLE_PREFIX + kind
    if year:
        name += " %d" % year
    if started_years:
        name += ", started %d year%s ago" % (started_years, "" if started_years == 1 else "s")
    return name


def site_answers(folder):
    """The settings a sample borrows from one of your gardens (where it is, the plan year, units, market), so the
    sample plans for your place; {} when there's no garden to borrow from (the example site, #169)."""
    if not folder:
        return {}
    try:
        settings = config.read(os.path.join(folder, paths.CONFIG_NAME))
    except (OSError, ValueError):
        return {}

    borrowed = {}
    for key in config.KEYS:
        if not key.startswith(("site.", "plan.", "units.", "market.")):
            continue
        value = config.get(settings, key)
        if value is not None:
            borrowed[key] = value
    return borrowed


def is_sample_folder(folder):
    """True for a garden this module made: its garden.toml names it 'Sample: …'."""
    try:
        settings = config.read(os.path.join(folder, paths.CONFIG_NAME))
    except (OSError, ValueError):
        return False
    return str(config.get(settings, "garden.name") or "").startswith(SAMPLE_PREFIX)


def make_sample(kind, started_years=0, replace=False, borrow_from=None, osname=None, year=None, today=None, bags=1):
    """Make the sample garden `kind` in the gardens folder, every curated window enabled at one bag.

    started_years: perennials were planted that many years before their window's date, so an established bed can be
    seen (annuals are planted fresh each year either way). borrow_from: a garden folder whose site and plan year the
    sample uses. replace: make it again over an earlier sample of the same name (never over another garden).

    year: a seasonal sample's season (winter 2028 is the one ending in March 2028); by default the one coming up,
    and then each crop whose planting time for it has passed is listed in "too_late", not planted for the season
    after (@hesco, 2026-12-16); a crop still in time that harvests before or after the season is listed in
    "outside_season" (#322).

    bags: how many bags of every planting (#305; @hesco: "N for each variety"), 1 by default.

    Returns {"kind", "name", "folder", "data", "purpose", "season", "year", "bags", "plantings": [SamplePlanting],
    "too_late": [SamplePlanting], "outside_season": [SamplePlanting], "borrowed_from", "harvest": {"lb", "lb_in_season", "metric"}}. Each planting
    carries its projected harvest (harvest_lb, and harvest_lb_in_season for a seasonal sample). The sample goes in your list of gardens; it never becomes the
    default."""
    kind = kind_name(kind)
    if started_years < 0:
        raise GardenError("started must be 0 or more years ago")
    if bags < 1:
        raise GardenError("bags must be 1 or more: every planting gets that many")
    today = today or datetime.date.today()

    answers = site_answers(borrow_from)
    season = []
    if kind in SEASON_DAYS:
        asked_for = year
        year = year or coming_season_year(kind, today)
        season = season_between(kind, year)
        if season[0][1] < today:
            raise GardenError("%s %d is over: name a season to come, such as %s %d"
                              % (kind, year, kind, coming_season_year(kind, today)))
        base_year = int(answers.get("plan.year") or workspace.default_year(today))
        answers["plan.year"] = plan_year_for(kind, year, base_year)
        year = asked_for and year

    name = display_name(kind, started_years, year)
    folder = os.path.join(paths.gardens_dir(osname), paths.garden_slug(name))
    remove_earlier_sample(folder, replace)

    start = later_winter_start(kind, season, today)
    summary = workspace.create(folder, {**answers, "garden.name": name}, set_default=False, start=start)
    connection = db.connect(summary["data"])
    too_late = []
    outside_season = []
    with connection:
        if season:
            made, too_late, outside_season = enable_best_windows(connection, curated(kind), season, today)
        else:
            made = enable_curated(connection, curated(kind))
    if started_years:
        with connection:
            establish_perennials(connection, made, started_years)
    if bags != 1:
        with connection:
            size_every_planting(connection, bags)
    dated(connection, made)
    harvest = projected_harvest(connection, made, season, is_metric(folder))
    variety_codes = codes.codes_by_name(connection, "variety")
    for left_out in too_late + outside_season:
        left_out.code = variety_codes.get(left_out.crop)
    model.update(connection, summary["data"], force=True)
    connection.close()

    return {"kind": kind, "name": name, "folder": folder, "data": summary["data"], "purpose": PURPOSE[kind],
            "season": season, "year": year, "bags": bags, "plantings": made, "harvest": harvest,
            "coming": bool(season) and (year is None or year <= coming_season_year(kind, today)),
            "too_late": too_late, "outside_season": outside_season, "borrowed_from": borrow_from,
            "started_years": started_years}


def remove_earlier_sample(folder, replace):
    """Clear the way for a sample: nothing there, or an earlier sample when replace is asked for."""
    if not os.path.exists(os.path.join(folder, paths.CONFIG_NAME)):
        return
    if not replace:
        raise GardenError("%s is already made. Open it: garden gardens open %s; or make it again: add --replace"
                          % (folder, os.path.basename(folder)))
    if not is_sample_folder(folder):
        raise GardenError("%s is a garden of yours, not a sample: it is left alone" % folder)
    shutil.rmtree(folder)


def enable_curated(connection, rows):
    """Add each curated window at one bag (its first planting only). Returns [SamplePlanting], in curated order."""
    delta = plant.year_delta(connection)
    made = []
    for row in rows:
        windows = plant.windows(connection, row["crop"], delta)
        key = next((key for key in windows
                    if key[1] == row["start_method"] and plant.shift_anchor(row["anchor"], delta) == key[0]), None)
        if key is None:
            raise GardenError("data/samples/feed_me: %s has no %s window at %s" % (row["crop"], row["start_method"],
                                                                         row["anchor"]))
        interval = plant.defaults(windows[key])[1]
        _, new_rows = plant.enable_plan(connection, row["crop"], row["crop"], key, windows[key], 1, interval, 1)
        plant.insert_rows(connection, row["crop"], row["crop"], new_rows)
        perennial = plant.is_perennial(variety_kind(connection, row["crop"]))
        made.append(SamplePlanting(row["crop"], "%s %s" % key, row["why"], perennial))
    return made


def days_in(first_harvest, last_harvest, season):
    """How many days of a harvest window fall in the season [(first day, last day)]."""
    return sum(max(0, (min(last_harvest, season_last) - max(first_harvest, season_first)).days + 1)
               for season_first, season_last in season)


def enable_best_windows(connection, rows, season, today=None):
    """Each curated crop in its window that harvests most in `season`, at one bag (#278 Q3). A crop none of whose
    windows harvests a week in that season is left out, and named in one of two lists (#322):
    too late, when its last planting date is before today, with the dates it would have harvested had it been
    planted on time; or outside the season, when it is still in time but harvests before or after the season,
    with its latest planting that comes nearest the season (or, when none reaches it, its curated window's dates).
    Returns ([SamplePlanting] kept, [SamplePlanting] too late, [SamplePlanting] outside the season), in curated
    order."""
    today = today or datetime.date.today()
    delta = plant.year_delta(connection)
    for row in rows:
        windows = plant.windows(connection, row["crop"], delta)
        for key, window_rows in windows.items():
            interval = plant.defaults(window_rows)[1]
            _, new_rows = plant.enable_plan(connection, row["crop"], row["crop"], key, window_rows, 1, interval, 1)
            plant.insert_rows(connection, row["crop"], row["crop"], new_rows)

    inputs = model.plan_inputs.read_inputs(connection)
    results = model.calculate_from_inputs(inputs)
    harvests = {}
    planting_ids = {}
    planting_dates = {}
    days_to_harvest = {}
    windows_late = {}
    for planting, calculated in zip(inputs.plantings, results.plantings):
        crop = calculated["variety"]
        window = (planting["anchor"], planting["start_method"])
        planting_ids.setdefault(crop, {}).setdefault(window, set()).add(planting["planting_id"])
        if calculated["first_harvest_date"] is not None:
            harvests.setdefault((crop, window),
                                (calculated["first_harvest_date"], calculated["harvest_window_end"]))
            planting_dates.setdefault((crop, window), calculated.get("action_date"))
            days_to_harvest.setdefault((crop, window), calculated.get("days_to_harvest"))
            windows_late.setdefault((crop, window), lateness.planting_lateness(planting, calculated, today))

    kept, too_late, outside_season = [], [], []
    for row in rows:
        crop = row["crop"]
        scored = {window: days_in(first, last, season) for (variety, window), (first, last) in harvests.items()
                  if variety == crop and not is_red(windows_late.get((variety, window)))}
        best = max(scored, key=scored.get) if scored else None
        curated_window = (plant.shift_anchor(row["anchor"], delta), row["start_method"])
        perennial = plant.is_perennial(variety_kind(connection, crop))
        keep = best is not None and scored[best] >= MIN_DAYS_IN_SEASON
        for window, ids in planting_ids.get(crop, {}).items():
            if keep and window == best:
                continue
            connection.executemany("DELETE FROM plantings WHERE planting_id = ?", [(planting_id,) for planting_id in ids])
        if keep:
            why = row["why"] if best == curated_window else "its window that feeds most in this season"
            planting = SamplePlanting(crop, "%s %s" % best, why, perennial)
            planting.lateness = windows_late.get((crop, best))
            kept.append(planting)
        else:
            left_out = SamplePlanting(crop, "%s %s" % curated_window, row["why"], perennial)
            first, last = harvests.get((crop, curated_window), (None, None))
            planted_on, nearest_first, nearest_last = last_planting_for(crop, harvests, planting_dates, season)
            if planting_time_has_passed(planted_on, today):
                left_out.first_harvest_date, left_out.harvest_window_end = as_if_on_time(first, last, season)
                left_out.lateness = graded(crop, curated_window, planted_on, today, days_to_harvest)
                too_late.append(left_out)
            elif planted_on is not None:
                left_out.action_date = planted_on
                left_out.first_harvest_date, left_out.harvest_window_end = nearest_first, nearest_last
                outside_season.append(left_out)
            else:
                left_out.first_harvest_date, left_out.harvest_window_end = first, last
                outside_season.append(left_out)
    return kept, too_late, outside_season


def last_planting_for(crop, harvests, planting_dates, season):
    """The latest planting of the crop that could harvest in `season` (#322): (planting date, first harvest,
    last harvest), or (None, None, None) when none of its windows reaches the season at all. The model dates each
    window in the plan's year, often the year after the season, so each is moved back by the whole years that bring
    its harvest into the season, as as_if_on_time does."""
    latest = (None, None, None)
    for (variety, window), (first, last) in harvests.items():
        planted_on = planting_dates.get((variety, window))
        if variety != crop or planted_on is None:
            continue

        years = years_back_to_feed(first, last, season)
        moved_first, moved_last = years_before(first, years), years_before(last, years)
        if days_in(moved_first, moved_last, season) == 0:
            continue

        moved_planting = years_before(planted_on, years)
        if latest[0] is None or moved_planting > latest[0]:
            latest = (moved_planting, moved_first, moved_last)
    return latest


def is_red(late):
    """True for a window planted so late it likely won't harvest (#289 Q1): it stays out of a sample."""
    return late is not None and late.is_red


def graded(crop, window, planted_on, today, days_to_harvest):
    """A too-late crop's lateness, graded as plantings are (#289): days since its last planting date for the season."""
    days = days_to_harvest.get((crop, window)) or 0
    days_late = (today - planted_on).days
    grade = lateness.grade_for(days_late, days) or lateness.LATE
    return lateness.Lateness(crop, None, None, planted_on, days_late, days, grade)


def planting_time_has_passed(last_planting_date, today):
    """True when a crop's last planting date is before today (#322: "too late" only when it really is).
    A crop with no planting date at all is not called too late: nothing says its time has passed."""
    return last_planting_date is not None and last_planting_date < today


def as_if_on_time(first_harvest, last_harvest, season):
    """The harvest window a too-late crop would have had in this season, had it been planted on time (#277,
    @hesco, 2026-12-17): the model dates it in the plan's year, often the year after, so it is moved back by whole
    years to where it feeds this season most. A window that can't reach the season at all keeps its own dates."""
    if first_harvest is None or last_harvest is None:
        return first_harvest, last_harvest

    years = years_back_to_feed(first_harvest, last_harvest, season)
    return years_before(first_harvest, years), years_before(last_harvest, years)


def years_back_to_feed(first_harvest, last_harvest, season):
    """How many whole years (0 to 3) to move a harvest window back so it feeds `season` most; 0 when moving it
    back doesn't help."""
    best_years = 0
    best_days = days_in(first_harvest, last_harvest, season)
    for years in (1, 2, 3):
        moved_days = days_in(years_before(first_harvest, years), years_before(last_harvest, years), season)
        if moved_days > best_days:
            best_years, best_days = years, moved_days
    return best_years


def variety_kind(connection, variety):
    """The variety's annual_perennial, as the varieties table has it."""
    found = connection.execute("SELECT annual_perennial FROM varieties WHERE variety = ?", (variety,)).fetchone()
    return found[0] if found else None


def size_every_planting(connection, bags):
    """Every planting of the sample at `bags` bags (both rows of a start-indoors and transplant pair)."""
    connection.execute("UPDATE plantings SET bags_to_plant = ? WHERE bags_to_plant > 0", (bags,))


def projected_harvest(connection, made, season, metric=False):
    """Each planting's projected harvest in lb, in all and within the season, set on the planting; returns the
    totals {"lb", "lb_in_season" (None without a season), "metric"} (#305: "31 lb in fall; 44 lb in all")."""
    found = calculated_by_crop(connection)
    total = 0.0
    in_season = 0.0

    for planting in made:
        if planting.crop not in found:
            continue
        _, calculated = found[planting.crop]
        pounds = float(calculated.get("est_total_yield_lb") or 0)
        planting.harvest_lb = pounds
        total += pounds

        if season and calculated["first_harvest_date"]:
            days = days_in(calculated["first_harvest_date"], calculated["harvest_window_end"], season)
            pounds_in_season = min(pounds, days * float(calculated.get("calc_lb_per_day") or 0))
            planting.harvest_lb_in_season = pounds_in_season
            in_season += pounds_in_season

    return {"lb": total, "lb_in_season": in_season if season else None, "metric": metric}


def is_metric(folder):
    """True when the sample garden's units are metric (garden.toml's units.system), so harvests show in kg."""
    try:
        settings = config.read(os.path.join(folder, paths.CONFIG_NAME))
    except (OSError, ValueError):
        return False
    return config.get(settings, "units.system") == "metric"


def calculated_by_crop(connection):
    """{crop: the calculated row of its planting in the bag} (start-indoors rows have no harvest of their own)."""
    inputs = model.plan_inputs.read_inputs(connection)
    results = model.calculate_from_inputs(inputs)
    found = {}
    for planting, calculated in zip(inputs.plantings, results.plantings):
        if calculated["first_harvest_date"] is None:
            continue
        found.setdefault(calculated["variety"], (planting, calculated))
    return found


def establish_perennials(connection, made, started_years):
    """Record each perennial as planted `started_years` before its window's date, and keep its harvest running to
    where the template's runs (the plan's horizon). A bed old enough to bear before the plan starts is shown bearing
    from the plan's first day (or the end of the winter stall, for a crop the stall slows): its yield is spread over
    the plan's weeks, not over years gone by."""
    plan_start = min(model.plan_inputs.read_inputs(connection).settings.anchor_dates.values())
    found = calculated_by_crop(connection)
    targets = {}

    for planting in made:
        if not planting.perennial or planting.crop not in found:
            continue
        row, calculated = found[planting.crop]
        started_on = years_before(calculated["action_date"], started_years)
        days_to_harvest = int(calculated["days_to_harvest"] or 0)
        bearing_from = max(started_on + datetime.timedelta(days=days_to_harvest), plan_start)
        targets[planting.crop] = (row, bearing_from, calculated["harvest_window_end"])
        record_started(connection, row, calculated, started_on, bearing_from)
        planting.started_on = started_on

    # The model may still slow a crop through the winter stall (it can't start bearing mid-stall); its first harvest
    # is the model's. The harvest still ends where the template's does.
    found = calculated_by_crop(connection)
    for crop, (row, bearing_from, template_end) in targets.items():
        first_harvest = found[crop][1]["first_harvest_date"]
        connection.execute(
            "UPDATE plantings SET harvest_window_days_override = ? "
            "WHERE planting_id = ? AND row_type = ? AND planting_number = ?",
            ((template_end - first_harvest).days, row["planting_id"], row["row_type"], row["planting_number"]))


def record_started(connection, row, calculated, started_on, bearing_from):
    """The planting as put in `started_on`: its date, its status, and a time to harvest that reaches bearing_from."""
    status = "transplanted" if calculated["transplant_date"] else "direct-sown"
    connection.execute(
        "UPDATE plantings SET planted_date_actual = ?, status = ?, days_to_harvest_override = ?, notes = ? "
        "WHERE planting_id = ? AND row_type = ? AND planting_number = ?",
        (started_on.isoformat(), status, (bearing_from - started_on).days,
         "Sample: started %s; shown bearing from %s." % (started_on.isoformat(), bearing_from.isoformat()),
         row["planting_id"], row["row_type"], row["planting_number"]))

    seeded_on = started_on - datetime.timedelta(days=int(calculated["indoor_lead_days"] or 0))
    connection.execute(
        "UPDATE plantings SET planted_date_actual = ?, status = 'seeded' "
        "WHERE planting_id = ? AND row_type = 'start indoors' AND planting_number = ?",
        (seeded_on.isoformat(), row["planting_id"], row["planting_number"]))


def years_before(day, years):
    """The same day `years` earlier (Feb 29 becomes Feb 28)."""
    try:
        return day.replace(year=day.year - years)
    except ValueError:
        return day.replace(year=day.year - years, day=28)


def dated(connection, made):
    """Fill in each planting's dates from the model, and its id and short code (what `garden plant bags` takes)."""
    found = calculated_by_crop(connection)
    with connection:
        codes.ensure(connection)
    code_of = codes.codes_by_name(connection, "planting")
    for planting in made:
        if planting.crop not in found:
            continue
        row, calculated = found[planting.crop]
        planting.planting_id = row["planting_id"]
        planting.code = code_of.get(row["planting_id"])
        planting.action_date = calculated["action_date"]
        planting.first_harvest_date = calculated["first_harvest_date"]
        planting.harvest_window_end = calculated["harvest_window_end"]
