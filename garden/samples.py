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

from . import codes, config, db, gardens, model, paths, plant, workspace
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
    """[(first day, last day)] of the season a seasonal sample aims at, in the plan year; [] for four-season and
    perennial-only. Winter gives both winters the plan reaches: the one the plan year opens in, and the next."""
    if kind not in SEASON_DAYS:
        return []
    (first_month, first_day), (last_month, last_day) = SEASON_DAYS[kind]
    if kind == "winter":
        return [(datetime.date(start_year, first_month, first_day), datetime.date(start_year + 1, last_month, last_day))
                for start_year in (year - 1, year)]
    return [(datetime.date(year, first_month, first_day), datetime.date(year, last_month, last_day))]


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


def display_name(kind, started_years=0):
    """'Sample: fall', or 'Sample: perennial-only, started 3 years ago'."""
    name = SAMPLE_PREFIX + kind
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


def make_sample(kind, started_years=0, replace=False, borrow_from=None, osname=None):
    """Make the sample garden `kind` in the gardens folder, every curated window enabled at one bag.

    started_years: perennials were planted that many years before their window's date, so an established bed can be
    seen (annuals are planted fresh each year either way). borrow_from: a garden folder whose site and plan year the
    sample uses. replace: make it again over an earlier sample of the same name (never over another garden).

    Returns {"kind", "name", "folder", "data", "purpose", "season", "plantings": [SamplePlanting], "borrowed_from"}.
    The sample goes in your list of gardens; it never becomes the default."""
    kind = kind_name(kind)
    if started_years < 0:
        raise GardenError("started must be 0 or more years ago")

    name = display_name(kind, started_years)
    folder = os.path.join(paths.gardens_dir(osname), paths.garden_slug(name))
    remove_earlier_sample(folder, replace)

    summary = workspace.create(folder, {**site_answers(borrow_from), "garden.name": name}, set_default=False)
    connection = db.connect(summary["data"])
    with connection:
        made = enable_curated(connection, curated(kind))
    if started_years:
        with connection:
            establish_perennials(connection, made, started_years)
    dated(connection, made)
    model.update(connection, summary["data"], force=True)
    connection.close()

    return {"kind": kind, "name": name, "folder": folder, "data": summary["data"], "purpose": PURPOSE[kind],
            "season": season_between(kind, summary["year"]), "plantings": made, "borrowed_from": borrow_from,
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


def variety_kind(connection, variety):
    """The variety's annual_perennial, as the varieties table has it."""
    found = connection.execute("SELECT annual_perennial FROM varieties WHERE variety = ?", (variety,)).fetchone()
    return found[0] if found else None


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
