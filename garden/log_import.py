"""`garden log import FILE`: merge entries made elsewhere (a phone, another computer: `garden log export`) into
this garden's log (#154). Entries already here, by id, are skipped, so importing a file twice changes nothing (Q4,
Q6); each entry keeps the source it was made on (or, if it has none, the file's name).

Notes transcribed into a spreadsheet come in as a .csv file, one entry per row: `garden log import harvest
harvests.csv` reads the columns `garden log import harvest --columns` prints (date, then that type's details, then
note and by); without a TYPE, a `type` column says each row's kind. The date is the day it happened, so a year of
notes typed in an afternoon still reads as a year. A row already imported is skipped, so the file can grow and be
imported again.

A .csv file in the layout of docs/ag_science/soil_temp.md (date, time, where, depth_in, temperature, unit, note: the
readings kept by hand before garden took them) comes in as soil-temp and air-temp entries."""
import csv
import json
import os

from . import db, identity, journal
from .cli import NOTHING, OK
from .db import GardenError

TARGET, NAME, HELP = "log", "import", "entries from a spreadsheet (.csv) or another device (.json); repeats are skipped"


def add_arguments(p):
    p.add_argument("words", nargs="*", metavar="[TYPE] FILE",
                   help="a .csv of entries (with TYPE: all of that kind; without: a `type` column), a garden log "
                        "export (.json), or temperature readings (docs/ag_science/soil_temp.md's layout)")
    p.add_argument("--columns", action="store_true", help="print the .csv columns to use (for TYPE, or for all)")


def run(a, out):
    entry_type_name, path = parse_words(a.words, a.columns)
    if a.columns:
        print(",".join(journal.csv_columns(entry_type_name)))
        return OK

    summary = import_file(db.data_dir(a.data_dir), path, entry_type_name, dry_run=a.dry_run)
    print_summary(summary, out)

    if a.dry_run or summary["added"]:
        return OK
    return NOTHING


def parse_words(words, columns_only):
    """(TYPE or None, FILE) from `[TYPE] FILE` (or `TYPE` alone with --columns)."""
    if columns_only:
        type_name = words[0] if words else None
        if type_name:
            journal.entry_type(type_name)              # a misspelled type says which there are
        return type_name, None
    if len(words) == 1:
        return None, words[0]
    if len(words) == 2:
        journal.entry_type(words[0])
        return words[0], words[1]
    raise GardenError("garden log import [TYPE] FILE: give the file (and, before it, the entry type of every row)")


def file_layout(path, entry_type_name=None):
    """What the file holds: "readings" (docs/ag_science/soil_temp.md's layout), "entries" (a spreadsheet, one entry
    per row) or "export" (a `garden log export` from another device)."""
    if not path.lower().endswith(".csv"):
        return "export"

    with open(path, newline="", encoding="utf-8-sig") as file:
        header = [column.strip() for column in next(csv.reader(file), [])]
    if header == journal.READINGS_CSV_HEADER and not entry_type_name:
        return "readings"
    return "entries"


def import_file(data_folder, path, entry_type_name=None, dry_run=False, recorded_by=None):
    """Bring one file's entries into the garden's log. Entries already here are skipped, so a file can be imported
    again. Returns what happened, for any client to show: {"file", "layout", "dry_run", "added", "skipped",
    "warnings"}; on a dry run of a spreadsheet, added and skipped are None (they are counted on import)."""
    layout = file_layout(path, entry_type_name)
    summary = {"file": path, "layout": layout, "dry_run": dry_run, "added": None, "skipped": None, "warnings": []}

    document = None
    if layout == "export":
        document = read_export(path)

    if dry_run:
        if document is not None:
            summary.update(preview_export(data_folder, document))
        return summary

    merged = merge_file(data_folder, path, layout, document, entry_type_name,
                        recorded_by or identity.default_name())
    summary.update(added=merged["added"], skipped=merged["skipped"], warnings=merged.get("warnings", []))
    return summary


def read_export(path):
    """A `garden log export` file's contents; a file that isn't JSON is refused with a message, not a traceback."""
    with open(path, encoding="utf-8") as file:
        try:
            return json.load(file)
        except ValueError as error:
            raise GardenError("%s isn't a garden log export (.json from `garden log export`): %s" % (path, error))


def preview_export(data_folder, document):
    connection = db.connect(data_folder, readonly=True)
    try:
        return journal.preview_import(connection, document)
    finally:
        connection.close()


def merge_file(data_folder, path, layout, document, entry_type_name, recorded_by):
    connection = db.connect(data_folder)
    try:
        if layout == "readings":
            return journal.import_readings_csv(connection, path, recorded_by=recorded_by)
        if layout == "entries":
            return journal.import_csv(connection, path, entry_type_name, recorded_by=recorded_by)
        return journal.import_entries(connection, document, source="file:%s" % os.path.basename(path))
    finally:
        connection.close()


def print_summary(summary, out):
    things = "readings" if summary["layout"] == "readings" else "entries"
    if summary["dry_run"]:
        if summary["added"] is None:
            out.info("Would import the %s in %s (rows already here are skipped)." % (things, summary["file"]))
        else:
            out.info("Would add %d entries, skip %d already here." % (summary["added"], summary["skipped"]))
        return

    for warning in summary["warnings"]:
        out.info("WARN  " + warning)
    out.info("ok    added %d %s, skipped %d already here" % (summary["added"], things, summary["skipped"]))
