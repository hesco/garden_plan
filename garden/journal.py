"""The garden log (#154): what was done in the garden, when, by whom, and how much, kept for later analysis.

**The schema** (the maintainer, 2026-12-11): one narrow `journal` table, one row per entry, with an `entry_type`.
What only some entry types need goes in related tables, linked by `journal_id`:

    journal_purchases   what was bought, from whom, for how much              (purchase)
    journal_seed_lots   seed on hand: bought, or saved from a planting          (purchase of seed, save-seed)
    journal_readings    measurements, one row each: soil and air temperature,   (soil-temp, air-temp, rain, sun,
                        rain, sun hours, a soil test's pH and nutrients          soil-test)
    journal_counts      seeds sown and seedlings up, for a germination rate     (germinate)
    journal_uses        what became of a harvest: eaten, preserved, given ...   (use)

So `water` needs the journal row alone, `germinate` one related table, and a seed `purchase` two
(journal_purchases and journal_seed_lots). ENTRY_TYPES below is that knowledge: which details each entry type
asks for, which it can't do without, and where each one is stored. The command (`garden log TYPE`), and later the
phone's and `garden serve`'s forms, ask for exactly those (Q7).

**Append-only** (Q6): an entry is never changed or deleted. Each gets its own id (a UUID) where it's made, so
entries made offline on a phone merge with the rest without clashing; a correction or a retraction is a new entry
that names the one it replaces (`supersedes`). `garden log import` skips ids already present, so a file imported
twice changes nothing (Q4, refined 2026-12-11 19:11).

**Where it lives** (Q4): the tables are in garden.sqlite, for queries; their text, one CSV per table in
`${data}/local/journal/`, is the record, written by `garden save` (or `garden data dump`) like the rest of the plan.
Rows sort by when they were recorded, so a new entry is one added line in `git diff`.

**Who and where** (#211 Q5): every entry records who made it (`recorded_by`) and on what (`source`), so a household
on the hosted service (#103) keeps each person's entries apart.

Plain functions that take a database connection and plain values and return data (#25); no prompting here.
"""
import csv
import datetime
import socket
import uuid

from .db import GardenError
from .schema import JOURNAL_COLS, RELATED_COLS

# ---------------------------------------------------------------------------------------------------------- units
GRAMS_PER_UNIT = {"g": 1.0, "kg": 1000.0, "oz": 28.349523125, "lb": 453.59237}
COUNT_UNITS = {"each", "heads", "bunches", "fruits", "plants", "seeds", "bags"}
UNIT_ALIASES = {"gram": "g", "grams": "g", "kilo": "kg", "kilos": "kg", "kgs": "kg", "ounce": "oz", "ounces": "oz",
                "pound": "lb", "pounds": "lb", "lbs": "lb", "#": "lb", "head": "heads", "bunch": "bunches",
                "fruit": "fruits", "plant": "plants", "seed": "seeds", "bag": "bags", "count": "each"}

DISPOSITIONS = ("eaten", "preserved", "stored", "given", "sold", "lost", "composted")

# What a purchase was for, so spending adds up by kind and can be held against the Budget (the maintainer,
# 2026-12-12: purchases are more than seed). A purchase naming a --variety is seed unless it says otherwise.
PURCHASE_CATEGORIES = ("seed", "plants", "soil", "amendments", "containers", "tools", "supplies", "water", "other")

# Readings: what each measurement entry records, and its unit (one journal_readings row per measure).
READING_UNITS = {"soil_temp": "F", "air_temp": "F", "rain": "in", "sun": "hours", "ph": "pH", "nitrogen": "ppm",
                 "phosphorus": "ppm", "potassium": "ppm", "organic_matter": "%"}


def unit_name(unit):
    """The unit as stored: lowercase, with the usual spellings folded in (lbs -> lb, ounces -> oz)."""
    if not unit:
        return None
    folded = unit.strip().lower()
    return UNIT_ALIASES.get(folded, folded)


def in_grams(quantity, unit):
    """A weight in grams (for totals across units), or None for a count or no quantity. Q2 (assumed meanwhile):
    weights are kept as entered and in grams; counts (heads, fruits) are kept as counts."""
    if quantity is None or unit_name(unit) not in GRAMS_PER_UNIT:
        return None
    return round(float(quantity) * GRAMS_PER_UNIT[unit_name(unit)], 3)


# ---------------------------------------------------------------------------------------------- the entry types
class Detail:
    """One thing an entry type asks for: its name (the option, --name), what to ask, whether the entry can do
    without it, and where it's stored: a journal column, or a related table's column."""

    def __init__(self, name, ask, required=False, table="journal", column=None, kind="text", choices=None):
        self.name = name
        self.ask = ask
        self.required = required
        self.table = table
        self.column = column or name
        self.kind = kind                    # text, number, date, flag
        self.choices = choices


# What to ask for a planting or a variety; the controller asks which kind first, when an entry takes either.
REFERENCE_QUESTIONS = {
    "planting": "which planting (its short code or planting_id, from `garden plant list`)",
    "variety": "which variety (its short code or name, from `garden find`)",
}


def _planting(required=False):
    return Detail("planting", REFERENCE_QUESTIONS["planting"], required)


def _variety(required=False):
    return Detail("variety", REFERENCE_QUESTIONS["variety"], required)


def _space(required=False, ask="where (a growing space: a bag size, a bed, the open ground)"):
    return Detail("space", ask, required)


def _amount(required=False, ask="how much", unit_ask="in what unit (lb, oz, g, kg, or a count: each, heads, ...)"):
    return [Detail("quantity", ask, required, kind="number"), Detail("unit", unit_ask, required)]


def _reading(measure, ask, required=True):
    return Detail(measure, ask, required, table="journal_readings", kind="number")


class EntryType:
    """An entry type: its name (the subcommand), what it's for, the details it asks for, the status a planting
    moves to when one is named, and the related tables it fills."""

    def __init__(self, name, help_text, details, group, planting_status=None, needs_one_of=()):
        self.name = name
        self.help = help_text
        self.details = details
        self.group = group
        self.planting_status = planting_status
        self.needs_one_of = needs_one_of       # at least one of these, e.g. a harvest of a planting or a variety

    def tables(self):
        """The related tables an entry of this type writes, besides `journal` (its foreign-key links)."""
        return sorted({detail.table for detail in self.details if detail.table != "journal"})


ENTRY_TYPES = {}


def _entry_type(*args, **kwargs):
    entry_type = EntryType(*args, **kwargs)
    ENTRY_TYPES[entry_type.name] = entry_type


# The life of a planting. With --planting, seed-start, direct-sow and plant-out also record the planting's status and
# planted date, as `garden plant status` does, so the plan's dates and projections follow (acceptance test 2).
_entry_type("seed-start", "seeds started indoors (trays, cells, soil blocks)",
            [_planting(), _variety(), *_amount(ask="how many seeds or cells", unit_ask="unit (seeds, cells)")],
            "planting", planting_status="seeded", needs_one_of=("planting", "variety"))
_entry_type("direct-sow", "seed sown where it will grow",
            [_planting(), _variety(), _space(), *_amount(ask="how many seeds, or how much seed")],
            "planting", planting_status="direct-sown", needs_one_of=("planting", "variety"))
_entry_type("plant-out", "seedlings or starts planted out into a bag, bed or the ground",
            [_planting(), _variety(), _space(), *_amount(ask="how many plants", unit_ask="unit (plants)")],
            "planting", planting_status="transplanted", needs_one_of=("planting", "variety"))
_entry_type("germinate", "seedlings up: how many came up of how many sown (a germination rate for the seed lot)",
            [_planting(), _variety(),
             Detail("sown", "how many seeds were sown", True, table="journal_counts", kind="number"),
             Detail("up", "how many came up", True, table="journal_counts", kind="number")],
            "planting", needs_one_of=("planting", "variety"))
_entry_type("thin", "seedlings thinned", [_planting(), _variety(), *_amount(ask="how many left")],
            "planting", needs_one_of=("planting", "variety"))
_entry_type("pot-up", "seedlings moved to bigger pots", [_planting(), _variety(), *_amount(ask="how many")],
            "planting", needs_one_of=("planting", "variety"))
_entry_type("harden-off", "seedlings set outside to toughen up before planting out", [_planting(), _variety()],
            "planting", needs_one_of=("planting", "variety"))
_entry_type("fail", "a planting died, bolted or was pulled early (say why in --note)",
            [_planting(), _variety(), _space(), Detail("note", "what happened, and why you think so", True)],
            "planting", needs_one_of=("planting", "variety"))

# Care.
_entry_type("water", "watered", [_planting(), _space(), *_amount(ask="how much water", unit_ask="unit (gal, l, min)")],
            "care")
_entry_type("feed", "fed: fertilizer, compost tea, fish emulsion ...",
            [_planting(), _space(), Detail("product", "what you fed", True), *_amount()], "care")
_entry_type("amend", "soil amended: compost, lime, top-dressing",
            [_space(), _planting(), Detail("product", "what you added", True), *_amount()], "care")
_entry_type("mulch", "mulched", [_space(), _planting(), Detail("product", "with what")], "care")
_entry_type("prune", "pruned, pinched, staked or trellised", [_planting(), _space()], "care")
_entry_type("cover", "covered: frost cloth, row cover, a tunnel", [_space(), _planting(), Detail("product", "with what")],
            "care")
_entry_type("uncover", "uncovered", [_space(), _planting()], "care")
_entry_type("pest", "a pest or disease seen, and what you did about it",
            [_planting(), _space(), Detail("product", "what pest or disease", True)], "care")
_entry_type("weed", "weeded", [_space(), _planting()], "care")
_entry_type("move", "bags (or plants) moved to another space",
            [_planting(), Detail("space", "moved to which space", True), Detail("from_space", "moved from where")],
            "care")

# Measurements: each reading is a journal_readings row.
_entry_type("soil-temp", "soil temperature (°F), at a depth (inches)",
            [_space(), _planting(), _reading("soil_temp", "the soil temperature, °F"),
             Detail("depth", "how deep, in inches", table="journal_readings", kind="number")], "measure")
_entry_type("air-temp", "air temperature (°F)", [_space(), _reading("air_temp", "the air temperature, °F")], "measure")
_entry_type("rain", "rain in the gauge (inches)", [_space(), _reading("rain", "inches of rain")], "measure")
_entry_type("sun", "hours of direct sun on a space (#124)", [_space(True), _reading("sun", "hours of direct sun")],
            "measure")
_entry_type("soil-test", "a soil test's results: pH, nutrients (#100)",
            [_space(True), _reading("ph", "pH", required=False), _reading("nitrogen", "nitrogen, ppm", required=False),
             _reading("phosphorus", "phosphorus, ppm", required=False),
             _reading("potassium", "potassium, ppm", required=False),
             _reading("organic_matter", "organic matter, %", required=False)], "measure")

# The food.
_entry_type("harvest", "a harvest, weighed (or counted)",
            [_planting(), _variety(), *_amount(required=True, ask="how much (its weight, or a count)")],
            "food", planting_status="harvesting", needs_one_of=("planting", "variety"))
_entry_type("use", "what became of a harvest: eaten, preserved, stored, given, sold, lost, composted",
            [_variety(True), *_amount(),
             Detail("as", "what became of it (%s)" % ", ".join(DISPOSITIONS), True, table="journal_uses",
                    column="disposition", choices=DISPOSITIONS),
             Detail("price", "what it sold for, in dollars", table="journal_uses", column="price_usd", kind="number")],
            "food")

# Buying and saving.
_entry_type("purchase", "anything bought for the garden: seed, plants, soil, amendments, bags, tools, supplies",
            [Detail("item", "what you bought", True, table="journal_purchases"),
             Detail("category", "what kind of thing (%s)" % ", ".join(PURCHASE_CATEGORIES), table="journal_purchases",
                    choices=PURCHASE_CATEGORIES),
             Detail("vendor", "from whom", table="journal_purchases"),
             *_amount(ask="how much you bought (a count, or a weight)"),
             Detail("cost", "what you paid for it all, in dollars", table="journal_purchases", column="cost_usd",
                    kind="number"),
             Detail("variety", "for seed: which variety (it becomes a seed lot)", table="journal_seed_lots")],
            "buy")
_entry_type("save-seed", "seed saved from your own plants",
            [Detail("variety", "which variety", True, table="journal_seed_lots"), _planting(),
             *_amount(ask="how much seed", unit_ask="unit (seeds, g, oz)")], "buy")

# Words.
_entry_type("note", "a note: what you noticed, or (--next-season) what to do differently next time",
            [Detail("note", "the note", True), _planting(), _variety(), _space(),
             Detail("next_season", "show it again when next season's plan is made", kind="flag")], "words")

GROUPS = {"planting": "the life of a planting", "care": "care", "measure": "measurements", "food": "the food",
          "buy": "buying and saving seed", "words": "notes"}


def entry_type(name):
    if name not in ENTRY_TYPES:
        raise GardenError("no log entry type %r. The types: %s" % (name, ", ".join(ENTRY_TYPES)))
    return ENTRY_TYPES[name]


# ---------------------------------------------------------------------------------------------- recording
def missing_details(entry_type_name, values):
    """[(detail name, what to ask)] for the details this entry type can't do without and `values` lacks.
    The controller asks for them; a missing one is a warning, never a refusal (rule 9)."""
    kind = entry_type(entry_type_name)
    missing = [(detail.name, detail.ask) for detail in kind.details if detail.required and _blank(values.get(detail.name))]
    if kind.needs_one_of and all(_blank(values.get(name)) for name in kind.needs_one_of):
        missing.append((kind.needs_one_of[0], "which %s" % " or ".join(kind.needs_one_of)))
    return missing


def _blank(value):
    return value is None or value == "" or value is False


def new_entry_id():
    return str(uuid.uuid4())


def now():
    """When an entry was recorded, to the microsecond: entries sort by it, in the database and in the text."""
    return datetime.datetime.now().astimezone().isoformat()


def this_source():
    """Where an entry was made, for "what came from where" (Q4): this command line, on this computer."""
    return "cli@%s" % socket.gethostname()


# `garden plant status` records the same steps in the log (acceptance test 2): status -> entry type.
ENTRY_TYPE_OF_STATUS = {"seeded": "seed-start", "direct-sown": "direct-sow", "transplanted": "plant-out"}


def record(connection, entry_type_name, values, happened_on=None, recorded_by=None, source=None, entry_id=None,
           recorded_at=None, supersedes=None, move_plan=True):
    """Add one entry, and its related rows. Returns the entry as a dict (with "warnings": details missing).

    values: {detail name: value} for this entry type's details (see ENTRY_TYPES); "note" is always allowed.
    With a planting named and the entry type moving a planting along (seed-start, direct-sow, plant-out,
    harvest), the planting's status and planted date are recorded too."""
    kind = entry_type(entry_type_name)

    entry = {"id": entry_id or new_entry_id(), "recorded_at": recorded_at or now(), "entry_type": kind.name,
             "happened_on": happened_on or datetime.date.today().isoformat(), "supersedes": supersedes,
             "recorded_by": recorded_by, "source": source or this_source()}
    for detail in kind.details:
        if detail.table == "journal" and detail.name not in ("quantity", "unit"):
            entry[detail.column] = values.get(detail.name)
    entry["note"] = values.get("note")
    entry["next_season"] = "true" if values.get("next_season") else None
    entry["quantity"] = _number(values.get("quantity"))
    entry["unit"] = unit_name(values.get("unit"))
    entry["quantity_g"] = in_grams(entry["quantity"], entry["unit"])
    entry["variety_code"], entry["planting_code"] = codes_of(connection, entry.get("variety"), entry.get("planting"))

    related = _related_rows(kind, entry["id"], values)
    _insert_entry(connection, entry, related)

    entry["warnings"] = ["no %s: %s" % (name, ask) for name, ask in missing_details(kind.name, values)]
    entry["warnings"] += unknown_references(connection, entry)
    entry["related"] = related
    entry["planting_moved"] = _move_planting_along(connection, kind, entry) if move_plan else None
    return entry


def _number(value):
    if value is None or value == "":
        return None
    number = float(value)
    return int(number) if number.is_integer() else number


def _related_rows(kind, entry_id, values):
    """{table: [row dict]} for the related tables this entry fills; readings are one row per measure given."""
    related = {}
    for detail in kind.details:
        value = values.get(detail.name)
        if detail.table == "journal" or _blank(value):
            continue
        if detail.table == "journal_readings":
            if detail.name == "depth":
                continue
            related.setdefault("journal_readings", []).append(
                {"journal_id": entry_id, "measure": detail.name, "reading": _number(value),
                 "unit": READING_UNITS.get(detail.name), "depth_in": _number(values.get("depth"))})
            continue
        row = related.setdefault(detail.table, [{"journal_id": entry_id}])[0]
        row[detail.column] = _number(value) if detail.kind == "number" else value

    if kind.name == "purchase" and "journal_purchases" in related:
        purchase = related["journal_purchases"][0]
        if not purchase.get("category"):
            purchase["category"] = "seed" if values.get("variety") else None

    if "journal_seed_lots" in related:
        lot = related["journal_seed_lots"][0]
        lot["origin"] = "saved" if kind.name == "save-seed" else "bought"
        lot["quantity"] = _number(values.get("quantity"))
        lot["unit"] = unit_name(values.get("unit"))
    return related


def _insert_entry(connection, entry, related):
    columns = JOURNAL_COLS
    connection.execute("INSERT INTO journal (%s) VALUES (%s)" % (", ".join('"%s"' % c for c in columns),
                                                                 ", ".join("?" * len(columns))),
                       [entry.get(column) for column in columns])
    for table, rows in related.items():
        table_columns = RELATED_COLS[table]
        for row in rows:
            connection.execute("INSERT INTO %s (%s) VALUES (%s)" % (table, ", ".join('"%s"' % c for c in table_columns),
                                                                    ", ".join("?" * len(table_columns))),
                               [row.get(column) for column in table_columns])
    connection.commit()


def codes_of(connection, variety, planting):
    """The short codes (#229) of the variety and planting an entry names, kept beside the names as typed."""
    from . import codes
    if not (variety or planting):
        return None, None
    codes.ensure(connection)
    variety_code = codes.codes_by_name(connection, "variety").get(variety) if variety else None
    planting_code = codes.codes_by_name(connection, "planting").get(planting) if planting else None
    return variety_code, planting_code


def unknown_references(connection, entry):
    """Warnings for a variety or planting the garden doesn't know. The database doesn't enforce these links (yet:
    a hosted Postgres might, #103), so the controller does, the gentle way (rule 9): the entry is kept as typed,
    and the warning says how to fix it, so the log stays clean enough to report from."""
    warnings = []
    variety = entry.get("variety")
    if variety and not connection.execute(
            "SELECT 1 FROM varieties WHERE variety = ? UNION SELECT 1 FROM planting_templates WHERE crop = ? "
            "UNION SELECT 1 FROM plantings WHERE species_variety = ? OR species_variety LIKE ?",
            (variety, variety, variety, variety + " — %")).fetchone():
        warnings.append("%r isn't a variety in this garden (kept as typed; `garden find %s` shows the names)"
                        % (variety, variety.split()[0][:3].lower()))
    planting = entry.get("planting")
    if planting and not connection.execute(
            "SELECT 1 FROM plantings WHERE planting_id = ? UNION SELECT 1 FROM planting_templates WHERE planting_id = ?",
            (planting, planting)).fetchone():
        warnings.append("%r isn't a planting in this garden (kept as typed; `garden plant list` shows them)" % planting)
    return warnings


def _move_planting_along(connection, kind, entry):
    """Record the planting's status (and planted date) as `garden plant status` does, when this entry moves a named
    planting along. Returns what changed, or None. An unknown planting is a warning, not a refusal (rule 9)."""
    if not (kind.planting_status and entry.get("planting")):
        return None
    from . import plant
    planted_date = entry["happened_on"] if kind.planting_status != "harvesting" else None
    row_type = {"seeded": "start indoors", "transplanted": "transplant"}.get(kind.planting_status)
    try:
        try:
            rows = plant.set_status(connection, entry["planting"], kind.planting_status, planted_date, row_type, None)
        except GardenError:
            if not row_type:
                raise
            # a planting without a start-indoors/transplant pair: its one row
            rows = plant.set_status(connection, entry["planting"], kind.planting_status, planted_date, None, None)
    except GardenError as error:
        entry["warnings"].append("the plan wasn't updated: %s" % error)
        return None
    connection.commit()
    return {"planting": entry["planting"], "status": kind.planting_status, "planted_date_actual": planted_date,
            "rows": len(rows)}


def retract(connection, entry_id, note=None, recorded_by=None, source=None):
    """Withdraw an entry: a new `retract` entry that supersedes it (append-only: nothing is deleted)."""
    if not connection.execute("SELECT 1 FROM journal WHERE id = ?", (entry_id,)).fetchone():
        raise GardenError("no log entry %s (garden log list shows each entry's id)" % entry_id)
    entry = {"id": new_entry_id(), "recorded_at": now(), "entry_type": "retract",
             "happened_on": datetime.date.today().isoformat(), "supersedes": entry_id, "note": note,
             "recorded_by": recorded_by, "source": source or this_source()}
    _insert_entry(connection, entry, {})
    return entry


# ---------------------------------------------------------------------------------------------- reading it back
def entries(connection, since=None, until=None, entry_type_name=None, variety=None, planting=None,
            include_superseded=False):
    """The log, oldest first, as dicts with their related rows; entries since replaced or retracted are left out
    unless include_superseded."""
    clauses, parameters = [], []
    for column, operator, value in (("happened_on", ">=", since), ("happened_on", "<=", until),
                                    ("entry_type", "=", entry_type_name), ("variety", "=", variety),
                                    ("planting", "=", planting)):
        if value:
            clauses.append('"%s" %s ?' % (column, operator))
            parameters.append(value)
    if not include_superseded:
        clauses.append("id NOT IN (SELECT supersedes FROM journal WHERE supersedes IS NOT NULL)")
        clauses.append("entry_type != 'retract'")
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = connection.execute("SELECT %s FROM journal%s ORDER BY happened_on, recorded_at, id"
                              % (", ".join('"%s"' % c for c in JOURNAL_COLS), where), parameters).fetchall()
    found = [dict(zip(JOURNAL_COLS, row)) for row in rows]
    for entry in found:
        entry["related"] = related_of(connection, entry["id"])
    return found


def related_of(connection, entry_id):
    related = {}
    for table, columns in RELATED_COLS.items():
        rows = connection.execute("SELECT %s FROM %s WHERE journal_id = ?" % (", ".join('"%s"' % c for c in columns),
                                                                             table), (entry_id,)).fetchall()
        if rows:
            related[table] = [dict(zip(columns, row)) for row in rows]
    return related


def find(connection, entry_id_start):
    """One entry by its id, or the start of it (as `git` takes a short hash)."""
    rows = connection.execute("SELECT id FROM journal WHERE id LIKE ?", (entry_id_start + "%",)).fetchall()
    if not rows:
        raise GardenError("no log entry %s (garden log list shows each entry's id)" % entry_id_start)
    if len(rows) > 1:
        raise GardenError("%s matches %d entries; give more of the id" % (entry_id_start, len(rows)))
    match = [entry for entry in entries(connection, include_superseded=True) if entry["id"] == rows[0][0]]
    return match[0]


def harvest_totals(connection, by="variety", since=None, until=None):
    """[{key, entries, grams, pounds, counts: {unit: n}}]: harvests added up by variety, planting, species or
    season (the year), from the current entries (corrections replace what they supersede)."""
    totals = {}
    for entry in entries(connection, since=since, until=until, entry_type_name="harvest"):
        key = _total_key(connection, entry, by)
        total = totals.setdefault(key, {"key": key, "entries": 0, "grams": 0.0, "counts": {}})
        total["entries"] += 1
        if entry["quantity_g"] is not None:
            total["grams"] += entry["quantity_g"]
        elif entry["quantity"] is not None and entry["unit"]:
            total["counts"][entry["unit"]] = total["counts"].get(entry["unit"], 0) + entry["quantity"]
    for total in totals.values():
        total["grams"] = round(total["grams"], 1)
        total["pounds"] = round(total["grams"] / GRAMS_PER_UNIT["lb"], 2)
    return sorted(totals.values(), key=lambda total: (str(total["key"])))


def _total_key(connection, entry, by):
    if by == "planting":
        return entry["planting"] or "(no planting)"
    if by == "season":
        return entry["happened_on"][:4]
    variety = entry["variety"] or _variety_of_planting(connection, entry["planting"])
    if by == "species":
        return (variety or "(no variety)").split("(")[0].split("'")[0].strip() or "(no variety)"
    return variety or "(no variety)"


def _variety_of_planting(connection, planting):
    if not planting:
        return None
    row = connection.execute("SELECT species_variety FROM plantings WHERE planting_id = ? LIMIT 1", (planting,)).fetchone()
    return row[0] if row else None


def spending_totals(connection, by="category", since=None, until=None):
    """[{key, purchases, cost_usd}]: what was spent, added up by category, vendor or month, from the current
    purchases (corrections replace what they supersede). A purchase without a cost counts, at $0, so it shows."""
    totals = {}
    for entry in entries(connection, since=since, until=until, entry_type_name="purchase"):
        for purchase in entry["related"].get("journal_purchases", [{}]):
            key = {"vendor": purchase.get("vendor"), "month": entry["happened_on"][:7]}.get(by, purchase.get("category"))
            total = totals.setdefault(key or "(none)", {"key": key or "(none)", "purchases": 0, "cost_usd": 0.0})
            total["purchases"] += 1
            total["cost_usd"] = round(total["cost_usd"] + float(purchase.get("cost_usd") or 0), 2)
    return sorted(totals.values(), key=lambda total: str(total["key"]))


# ---------------------------------------------------------------------------------------------- moving entries
def export_entries(connection, since=None):
    """Every entry (superseded ones included: the history travels too), for `garden log import` elsewhere."""
    return {"format": "garden-log", "version": 1, "entries": entries(connection, since=since, include_superseded=True)}


def check_export(document):
    if document.get("format") != "garden-log":
        raise GardenError("not a garden log export (no \"format\": \"garden-log\")")


def preview_import(connection, document):
    """What import_entries would do, without doing it (a dry run): {"added": n, "skipped": n}."""
    check_export(document)
    known_ids = {row[0] for row in connection.execute("SELECT id FROM journal")}
    incoming = document.get("entries", [])
    new_entries = [entry for entry in incoming if entry["id"] not in known_ids]
    return {"added": len(new_entries), "skipped": len(incoming) - len(new_entries)}


def import_entries(connection, document, source=None):
    """Merge entries from another device or garden. Ids already here are skipped, so importing twice changes
    nothing (Q4, Q6). Returns {"added": n, "skipped": n}."""
    check_export(document)
    added = skipped = 0
    for entry in document.get("entries", []):
        if connection.execute("SELECT 1 FROM journal WHERE id = ?", (entry["id"],)).fetchone():
            skipped += 1
            continue
        if source and not entry.get("source"):
            entry["source"] = source
        related = entry.get("related") or {}
        _insert_entry(connection, entry, {table: rows for table, rows in related.items() if table in RELATED_COLS})
        added += 1
    return {"added": added, "skipped": skipped}


READINGS_CSV_HEADER = ["date", "time", "where", "depth_in", "temperature", "unit", "note"]


def import_readings_csv(connection, path, recorded_by=None):
    """Temperature readings kept by hand in docs/ag_science/soil_temp.md's layout (date, time, where, depth_in,
    temperature, unit, note), as soil-temp entries (air-temp where `where` starts with "air"). Each row's id comes
    from its own content, so importing the same file again skips what's already here. Celsius is kept in °F, with the
    reading as entered in the note. Returns {"added": n, "skipped": n}."""
    added = skipped = 0
    with open(path, newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    for row in rows:
        entry_id = str(uuid.uuid5(uuid.NAMESPACE_URL, "garden-log:readings:" + "|".join(
            (row.get(column) or "").strip() for column in READINGS_CSV_HEADER)))
        if connection.execute("SELECT 1 FROM journal WHERE id = ?", (entry_id,)).fetchone():
            skipped += 1
            continue
        where = (row.get("where") or "").strip()
        is_air = where.lower().startswith("air")
        temperature, note = _fahrenheit(row.get("temperature"), row.get("unit")), (row.get("note") or "").strip()
        if (row.get("unit") or "F").strip().upper() == "C" and temperature is not None:
            note = ("%s (entered %s C)" % (note, row["temperature"].strip())).strip()
        when = (row.get("date") or "").strip() or None
        values = {"space": where, "note": note or None, ("air_temp" if is_air else "soil_temp"): temperature,
                  "depth": None if is_air else (row.get("depth_in") or None)}
        recorded_at = "%sT%s" % (when, (row.get("time") or "00:00").strip()) if when else None
        record(connection, "air-temp" if is_air else "soil-temp", values, happened_on=when, recorded_by=recorded_by,
               source="file:%s" % path.rsplit("/", 1)[-1], entry_id=entry_id, recorded_at=recorded_at)
        added += 1
    return {"added": added, "skipped": skipped}


def _fahrenheit(value, unit):
    if value in (None, ""):
        return None
    number = float(value)
    if (unit or "F").strip().upper() == "C":
        number = number * 9 / 5 + 32
    return round(number, 1)


# ---------------------------------------------------------------------------------------------- transcribing notes
def csv_columns(entry_type_name=None):
    """The columns `garden log import [TYPE] FILE.csv` reads: the date, then the entry type's details, then the
    note and who did it. Without a TYPE, a `type` column says each row's entry type (any detail columns of any type)."""
    if entry_type_name:
        details = [detail.name for detail in entry_type(entry_type_name).details]
    else:
        details = []
        for kind in ENTRY_TYPES.values():
            details.extend(detail.name for detail in kind.details if detail.name not in details)
    lead = ["date"] if entry_type_name else ["date", "type"]
    return lead + [name for name in details if name != "note"] + ["note", "by"]


def import_csv(connection, path, entry_type_name=None, recorded_by=None):
    """Entries transcribed into a spreadsheet: one row each, in csv_columns()'s layout (columns may come in any
    order, and any may be left out). The date is when it happened; recorded_at is now. Each row's id comes from its
    content, so a file imported again skips the rows already here. Returns {"added", "skipped", "warnings"}."""
    added = skipped = 0
    warnings = []
    source = "file:%s" % path.rsplit("/", 1)[-1]
    with open(path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        rows = [{(key or "").strip().lower(): (value or "").strip() for key, value in row.items()} for row in reader]
    for line_number, row in enumerate(rows, start=2):
        type_name = entry_type_name or row.get("type")
        if not type_name or type_name not in ENTRY_TYPES:
            warnings.append("line %d: no entry type %r: skipped (garden log types lists them)" % (line_number, type_name))
            continue
        entry_id = str(uuid.uuid5(uuid.NAMESPACE_URL, "garden-log:csv:%s:%s" % (
            type_name, "|".join("%s=%s" % (key, row[key]) for key in sorted(row) if row[key]))))
        if connection.execute("SELECT 1 FROM journal WHERE id = ?", (entry_id,)).fetchone():
            skipped += 1
            continue
        values = {name: value for name, value in row.items() if value not in ("",) and name not in ("date", "type", "by")}
        entry = record(connection, type_name, values, happened_on=row.get("date") or None,
                       recorded_by=row.get("by") or recorded_by, source=source, entry_id=entry_id)
        warnings.extend("line %d: %s" % (line_number, warning) for warning in entry["warnings"])
        added += 1
    return {"added": added, "skipped": skipped, "warnings": warnings}
