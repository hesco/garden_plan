"""Carry a plan into next year (#14, `garden plant rollover YEAR`): a new garden for YEAR with this plan's plantings.

A plan is one growing year (a new plan year is a new garden, `garden init --year`). Rolling over makes that new
garden from this one: the same garden.toml answers with the new year, this garden's shared data (with your
corrections: crops, seed prices, aliases) instead of the shipped copy, and this plan's enabled plantings with their
anchors moved by the years between (LSF27 -> LSF28, in planting_id too), their status back to "planned" and no
planted dates. Perennials already in their bags are not planted again unless asked: they keep growing.

No printing (#25): rollover() returns a summary; `garden plant rollover` prints it.
"""
import os

from . import config, db, paths, schema, textio, workspace
from .db import GardenError
from .imp_ods import crop_of
from .plant import shift_anchor

CARRIED_STATUS = "planned"


def plan_year(connection):
    """The plan's year: the year of its first last-spring-frost anchor (LSF27 -> 2027)."""
    years = sorted(int(name[3:]) for (name,) in connection.execute("SELECT a FROM settings")
                   if isinstance(name, str) and name.startswith("LSF") and name[3:].isdigit())
    if not years:
        raise GardenError("this plan has no LSF anchor on Settings: cannot tell its year")
    return 2000 + years[0]


def is_perennial(annual_perennial):
    return str(annual_perennial or "").strip().lower().startswith("perennial")


def plantings_to_carry(connection, all_rows=False, include_perennials=False):
    """(rows to carry, [perennial varieties left in their bags])."""
    life_cycles = dict(connection.execute("SELECT variety, annual_perennial FROM varieties"))
    columns = textio.table_cols("plantings")
    rows = [dict(zip(columns, values)) for values in connection.execute(
        "SELECT %s FROM plantings ORDER BY ord" % ", ".join('"%s"' % column for column in columns))]
    carried, perennials_left = [], set()
    for row in rows:
        enabled = (row.get("bags_to_plant") or 0) > 0
        if not (enabled or all_rows):
            continue
        variety = crop_of(row["species_variety"])
        if enabled and not include_perennials and is_perennial(life_cycles.get(variety)):
            perennials_left.add(variety)
            continue
        carried.append(row)
    return carried, sorted(perennials_left)


def moved_planting(row, years):
    """The planting for the new year: anchors moved, status back to planned, no planted date."""
    moved = dict(row)
    moved["anchor"] = shift_anchor(row["anchor"], years)
    moved["planting_id"] = "|".join(shift_anchor(part, years) for part in str(row["planting_id"]).split("|"))
    moved["status"] = CARRIED_STATUS if (row.get("bags_to_plant") or 0) > 0 else row.get("status")
    moved["planted_date_actual"] = None
    return moved


def rollover(data_folder, target, year, all_rows=False, include_perennials=False, set_default=False):
    """Make the garden for `year` in `target` from this one. Returns {"target", "from_year", "year", "carried",
    "perennials_left", "created"}. GardenError when the text of this garden is behind its database (run
    `garden data dump` first: the new garden starts from that text) or the year is not after this plan's."""
    connection = db.connect(data_folder, readonly=True)
    try:
        from_year = plan_year(connection)
        if year <= from_year:
            raise GardenError("roll over into a later year than %d" % from_year)
        stale = textio.stale_files(connection, data_folder)
        shared_stale = [path for path in stale if not path.startswith("local/")]
        if shared_stale:
            raise GardenError("this garden's text is behind its database (%s): run `garden data dump` first, "
                              "so the new garden gets your corrections" % ", ".join(shared_stale))
        carried, perennials_left = plantings_to_carry(connection, all_rows, include_perennials)
    finally:
        connection.close()

    years = year - from_year
    answers = garden_answers(data_folder)
    answers["plan.year"] = year
    created = workspace.create(target, answers, source=data_folder, set_default=set_default)

    new_data = created["data"]
    connection = db.connect(new_data)
    try:
        with connection:
            moved = [moved_planting(row, years) for row in carried]
            columns = textio.table_cols("plantings")
            db.insert(connection, "plantings", [[row.get(column) for column in columns] for row in moved], columns)
        for relative, text in textio.render_all(connection).items():
            textio.write_if_changed(os.path.join(new_data, relative), text)
    finally:
        connection.close()
    return {"target": os.path.abspath(target), "from_year": from_year, "year": year, "carried": len(carried),
            "perennials_left": perennials_left, "created": created}


def garden_answers(data_folder):
    """This garden's garden.toml values, as answers for the new one (paths stay the new garden's own)."""
    workspace_folder = paths._ws_of(data_folder)
    if not workspace_folder:
        return {}
    settings = config.read(os.path.join(workspace_folder, paths.CONFIG_NAME))
    answers = {}
    for key in config.KEYS:
        if key.startswith("paths."):
            continue
        value = config.get(settings, key)
        if value is not None:
            answers[key] = value
    return answers
