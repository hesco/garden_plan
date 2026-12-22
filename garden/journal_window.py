"""The garden journal from the window (#480): the same entries as `garden log`, recorded and listed through the API.
A missing detail is a warning on the entry, never a refusal (rule 9)."""
import re
import socket

from . import codes, db, identity, journal


def entry_types():
    """Every kind of entry, in the order `garden log types` gives them, with the details each asks for."""
    return [{"name": kind.name, "help": for_the_window(kind.help), "group": kind.group,
             "needs_one_of": list(kind.needs_one_of),
             "details": [{"name": detail.name, "ask": for_the_window(detail.ask), "required": detail.required,
                          "kind": detail.kind,
                          "choices": detail.choices}
                         for detail in kind.details]}
            for kind in journal.ENTRY_TYPES.values()]


# The kinds used most, in one short group shown first: the phone app's Everyday (phone/src/garden_phone/notebook.py,
# CHOSEN_FIRST), so both choose the same way (#496)
EVERYDAY = "Everyday"
EVERYDAY_KINDS = ("harvest", "direct-sow", "seed-start", "plant-out", "water", "note")


def entry_groups(for_a_planting=False):
    """The groups to choose from first, Everyday then garden's (journal.GROUPS, in order), each with its kinds'
    names: what happened is chosen in two short steps, not from all of them at once (#496). for_a_planting: only the
    kinds that can name a planting or a variety, for the Plan page's Log… (#504)."""
    def offered(name):
        if not for_a_planting:
            return True
        return bool({detail.name for detail in journal.ENTRY_TYPES[name].details} & NAMES_A_PLANTING)

    everyday = [name for name in EVERYDAY_KINDS if name in journal.ENTRY_TYPES and offered(name)]
    groups = [{"title": EVERYDAY, "kinds": everyday}]

    for group, title in journal.GROUPS.items():
        kinds = [name for name, kind in journal.ENTRY_TYPES.items() if kind.group == group and offered(name)]
        if kinds:
            groups.append({"title": title[0].upper() + title[1:], "kinds": kinds})
    return groups


# The details by which an entry names what it happened to, on the Plan page (#504)
NAMES_A_PLANTING = {"planting", "variety"}


def latest_entries(data_folder, limit=30):
    """The newest entries first, each with a line saying what it was (as `garden log list` does)."""
    from .log_entry import describe_entry

    connection = db.connect(data_folder, readonly=True)
    try:
        entries = journal.entries(connection)
    finally:
        connection.close()

    newest_first = list(reversed(entries))[:limit] if limit else list(reversed(entries))
    return [{"id": entry["id"], "short_id": entry["id"][:8], "entry_type": entry["entry_type"],
             "happened_on": entry["happened_on"], "described": describe_entry(entry)}
            for entry in newest_first]


def record_entry(data_folder, entry_type_name, values, happened_on=None, recorded_by=None):
    """Record one entry. values: {detail name: value}, as the entry type's details name them, plus "note".
    Returns the entry with its warnings (details it lacks, names garden doesn't know)."""
    from .log_entry import describe_entry

    journal.entry_type(entry_type_name)
    values = {name: value for name, value in (values or {}).items() if value not in (None, "")}

    connection = db.connect(data_folder)
    try:
        for kind in ("variety", "planting"):
            # a short code (#229) stands for the name, as on the command line
            if values.get(kind):
                values[kind] = codes.resolve(connection, kind, values[kind]) or values[kind]
        entry = journal.record(connection, entry_type_name, values, happened_on=happened_on or None,
                               recorded_by=recorded_by or identity.default_name(),
                               source="window@%s" % socket.gethostname())
    finally:
        connection.close()

    return {"id": entry["id"], "short_id": entry["id"][:8], "entry_type": entry["entry_type"],
            "happened_on": entry["happened_on"], "described": describe_entry(entry),
            "warnings": entry["warnings"], "planting_moved": entry.get("planting_moved")}


# The command line's words for its own options and commands, which mean nothing in the window:
# "(say why in --note)", ", from `garden plant list`", "(--next-season) "
COMMAND_LINE_WORDS = re.compile(r",? from `[^`]*`|\s*\((?:say [^)]*)?--[a-z-]+[^)]*\)\s*|`[^`]*`")


def for_the_window(text):
    """An entry type's words without the command line's options and commands."""
    cleaned = COMMAND_LINE_WORDS.sub(" ", text or "")
    return re.sub(r"\s+", " ", cleaned).replace("( ", "(").replace(" )", ")").replace("()", "").strip()
