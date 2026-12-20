"""The phone's garden notebook (#359): a garden of its own on the phone, entries recorded into its log with garden's
own code (garden/journal.py), and the log exported as a file for `garden log import` on the desktop.

Plain functions, no interface: the app (app.py) calls them, and so do the tests, on the desktop and on the phone.
"""
import datetime
import json
import os

from garden import db, journal, workspace

GARDEN_FOLDER = "garden"
GARDEN_NAME = "Phone garden"
SOURCE = "phone"
EXPORT_PREFIX = "garden-log_phone"
CHOSEN_FIRST = ("harvest", "direct-sow", "seed-start", "plant-out", "water", "note")
EVERYDAY = "Everyday"
# Details the form always has, and ones the phone can't fill yet (a planting needs the desktop's plan, #347).
FORM_DETAILS = ("variety", "quantity", "unit", "note")
NOT_ON_THE_PHONE = ("planting",)
UNITS = ("lb", "oz", "kg", "g", "each", "heads", "bunches", "fruits", "plants", "seeds")


def prepare_home(app_data):
    """garden keeps its settings under HOME; a phone app's home is its own data folder."""
    os.environ["HOME"] = str(app_data)
    os.environ["XDG_CONFIG_HOME"] = os.path.join(str(app_data), ".config")


def ensure_garden(app_data):
    """The phone's garden, made on first use. Returns its data folder."""
    prepare_home(app_data)
    target = os.path.join(str(app_data), GARDEN_FOLDER)
    data = os.path.join(target, "data")

    if not os.path.exists(db.db_path(data)):
        workspace.create(target, {"garden.name": GARDEN_NAME}, set_default=False)
    return data


def entry_groups():
    """The groups of kinds, as menu titles, in garden's order ("The life of a planting", "Care" …), with an
    "Everyday" group first: the kinds used most, so one short menu covers most days."""
    titles = [EVERYDAY] + [title[0].upper() + title[1:] for title in journal.GROUPS.values()]
    return titles


def entry_types_in(group_title):
    """The kinds in one group, by its menu title: Everyday's own order, else garden's (garden log types)."""
    if group_title == EVERYDAY:
        return [name for name in CHOSEN_FIRST if name in journal.ENTRY_TYPES]
    for group, title in journal.GROUPS.items():
        if title[0].upper() + title[1:] == group_title:
            return [name for name, kind in journal.ENTRY_TYPES.items() if kind.group == group]
    return []


def entry_type_names():
    """The kinds of entry, the everyday ones first, then the rest alphabetically."""
    rest = sorted(name for name in journal.ENTRY_TYPES if name not in CHOSEN_FIRST)
    return [name for name in CHOSEN_FIRST if name in journal.ENTRY_TYPES] + rest


def extra_details(entry_type_name):
    """The details a kind asks for beyond the form's own (crop, amount, note): a purchase's item, category, vendor and
    cost; a reading's number; a use's what-became-of-it. Each is a journal.Detail (name, ask, kind, choices)."""
    kind = journal.entry_type(entry_type_name)
    return [detail for detail in kind.details if detail.name not in FORM_DETAILS + NOT_ON_THE_PHONE]


def detail_label(detail):
    """A field's label: 'from_space' -> 'From space'."""
    words = detail.name.replace("_", " ")
    return words[0].upper() + words[1:]


def find_vendors(data, typed, how_many=8):
    """The vendors garden knows (its seed vendors) matching what was typed, as find_varieties does for crops."""
    words = typed.lower().split()
    if not words:
        return []

    connection = db.connect(data, readonly=True)
    try:
        names = [row[0] for row in connection.execute("SELECT vendor FROM seed_vendors")]
    finally:
        connection.close()

    matches = [name for name in names if all(word in name.lower() for word in words)]
    matches.sort(key=lambda name: (not name.lower().startswith(words[0]), name.lower()))
    return matches[:how_many]


def entry_values(entry_type_name, crop=None, quantity=None, unit=None, note=None, extra=None):
    """What journal.record expects for this kind of entry: the crop goes where the kind keeps it (its variety), or
    into the note when the kind has no place for one."""
    kind = journal.entry_type(entry_type_name)
    detail_names = {detail.name for detail in kind.details}
    values = {"note": note or None}

    if crop and "variety" in detail_names:
        values["variety"] = crop
    elif crop:
        values["note"] = "%s: %s" % (crop, note) if note else crop

    if quantity not in (None, "") and "quantity" in detail_names:
        values["quantity"] = str(quantity)
        values["unit"] = unit

    for name, value in (extra or {}).items():
        if name in detail_names and value not in (None, ""):
            values[name] = str(value)
    return values


def record(data, entry_type_name, happened_on=None, crop=None, quantity=None, unit=None, note=None, recorded_by=None,
           replaces=None, extra=None):
    """Record one entry. Returns it, with "warnings": what it lacks (never a refusal: rule 9). replaces: the id of an
    entry this one corrects; that one then drops out of the log (it stays in the history)."""
    values = entry_values(entry_type_name, crop, quantity, unit, note, extra)
    connection = db.connect(data)
    try:
        with connection:
            return journal.record(connection, entry_type_name, values, happened_on=happened_on or None,
                                  recorded_by=recorded_by, source=SOURCE, supersedes=replaces, move_plan=False)
    finally:
        connection.close()


def find_varieties(data, typed, how_many=8):
    """The garden's varieties matching what was typed, for the Crop field to offer as it's typed (@hesco, 2026-12-19:
    "prompt me with options derived from a search of the db"). Every word typed must appear, in any case; names that
    start with the first word come first, then the rest alphabetically. Nothing typed, nothing offered."""
    words = typed.lower().split()
    if not words:
        return []

    connection = db.connect(data, readonly=True)
    try:
        names = [row[0] for row in connection.execute("SELECT variety FROM varieties")]
    finally:
        connection.close()

    matches = [name for name in names if all(word in name.lower() for word in words)]
    matches.sort(key=lambda name: (not name.lower().startswith(words[0]), name.lower()))
    return matches[:how_many]


def recent(data, how_many=20):
    """The latest entries, newest first, each as one line: date, kind, crop, amount, note."""
    connection = db.connect(data, readonly=True)
    try:
        entries = journal.entries(connection)
    finally:
        connection.close()

    lines = []
    for entry in sorted(entries, key=lambda entry: (entry["happened_on"], entry["recorded_at"]), reverse=True):
        lines.append(entry_line(entry))
    return lines[:how_many]


def detail_value(entry, detail):
    """A detail's value from an entry as journal.entries gives it: a journal column, or its related table's row."""
    if detail.table == "journal":
        return entry.get(detail.column)
    rows = (entry.get("related") or {}).get(detail.table) or []
    return rows[0].get(detail.column) if rows else None


def recent_entries(data, how_many=20):
    """The latest entries themselves, newest first (dicts, as journal.entries gives them), for tapping."""
    connection = db.connect(data, readonly=True)
    try:
        entries = journal.entries(connection)
    finally:
        connection.close()
    entries.sort(key=lambda entry: (entry["happened_on"], entry["recorded_at"]), reverse=True)
    return entries[:how_many]


def withdraw(data, entry_id, note="withdrawn on the phone"):
    """Withdraw an entry made in error: a retract entry that supersedes it. Nothing is deleted; it leaves the log and
    stays in the history (the desktop's import keeps both)."""
    connection = db.connect(data)
    try:
        with connection:
            return journal.retract(connection, entry_id, note=note, source=SOURCE)
    finally:
        connection.close()


def form_values(entry):
    """An entry's values as the form holds them: kind, date, crop, quantity, unit, note (to correct or copy it)."""
    extra = {}
    for detail in extra_details(entry["entry_type"]):
        value = detail_value(entry, detail)
        if value not in (None, ""):
            extra[detail.name] = value
    return {"kind": entry["entry_type"], "happened_on": entry["happened_on"], "crop": entry.get("variety") or "",
            "quantity": entry.get("quantity"), "unit": entry.get("unit") or "", "note": entry.get("note") or "",
            "extra": extra}


def entry_line(entry):
    """'2026-12-18  harvest  Kale (variety TBD)  1.5 lb  first cut'."""
    amount = ""
    if entry.get("quantity") is not None:
        amount = "%g %s" % (entry["quantity"], entry.get("unit") or "")

    extras = []
    for detail in extra_details(entry["entry_type"]):
        value = detail_value(entry, detail)
        if value in (None, ""):
            continue
        extras.append("$%.2f" % float(value) if detail.name == "cost" else str(value))

    parts = [entry["happened_on"], entry["entry_type"], entry.get("variety") or "", amount.strip()] + extras + [
        entry.get("note") or ""]
    return "  ".join(part for part in parts if part)


def export(data, folder, now=None):
    """Write the whole log as a file `garden log import` reads, into `folder`. Returns its path. Until the
    .gardenlog bundle (#343), it is the JSON `garden log export` writes, named for the phone and the time."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    connection = db.connect(data, readonly=True)
    try:
        document = journal.export_entries(connection)
    finally:
        connection.close()

    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "%s_%s.json" % (EXPORT_PREFIX, now.strftime("%Y%m%dT%H%M%SZ")))
    with open(path, "w", encoding="utf-8") as export_file:
        json.dump(document, export_file, indent=2, default=str)
        export_file.write("\n")
    return path

# -------------------------------------------------------------------------------------------------------------------
# GARDEN_NAME       the phone's own garden; its site is the example site until the desktop sends a plan (#347).
# SOURCE            each entry's `source`, so the desktop can tell which entries came from a phone.
# CHOSEN_FIRST      the kinds of entry used most in the beds; the rest follow, as `garden log types` lists them.
# move_plan=False   the phone records; moving plantings along their statuses is the desktop's, on import.
