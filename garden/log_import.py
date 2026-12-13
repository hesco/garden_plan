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
from .cli import ERROR, NOTHING, OK
from .db import GardenError

TARGET, NAME, HELP = "log", "import", "entries from a spreadsheet (.csv) or another device (.json); repeats are skipped"


def add_arguments(p):
    p.add_argument("words", nargs="*", metavar="[TYPE] FILE",
                   help="a .csv of entries (with TYPE: all of that kind; without: a `type` column), a garden log "
                        "export (.json), or temperature readings (docs/ag_science/soil_temp.md's layout)")
    p.add_argument("--columns", action="store_true", help="print the .csv columns to use (for TYPE, or for all)")


def run(a, out):
    entry_type_name, a.file = parse_words(a.words, a.columns)
    if a.columns:
        print(",".join(journal.csv_columns(entry_type_name)))
        return OK
    if a.file.lower().endswith(".csv"):
        with open(a.file, newline="", encoding="utf-8-sig") as file:
            header = [column.strip() for column in next(csv.reader(file), [])]
        if header == journal.READINGS_CSV_HEADER and not entry_type_name:
            return import_readings(a, out)
        return import_entries_csv(a, out, entry_type_name)
    with open(a.file, encoding="utf-8") as file:
        document = json.load(file)
    connection = db.connect(db.data_dir(a.data_dir), readonly=a.dry_run)
    try:
        if a.dry_run:
            known = {row[0] for row in connection.execute("SELECT id FROM journal")}
            new = [entry for entry in document.get("entries", []) if entry["id"] not in known]
            out.info("Would add %d entries, skip %d already here." % (len(new), len(document.get("entries", [])) - len(new)))
            return OK
        merged = journal.import_entries(connection, document, source="file:%s" % os.path.basename(a.file))
    finally:
        connection.close()
    out.info("ok    added %d entries, skipped %d already here" % (merged["added"], merged["skipped"]))
    return OK if merged["added"] else NOTHING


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


def import_entries_csv(a, out, entry_type_name):
    """A spreadsheet of entries, one per row."""
    if a.dry_run:
        out.info("Would import the entries in %s (rows already here are skipped)." % a.file)
        return OK
    connection = db.connect(db.data_dir(a.data_dir))
    try:
        merged = journal.import_csv(connection, a.file, entry_type_name, recorded_by=identity.default_name())
    finally:
        connection.close()
    for warning in merged["warnings"]:
        out.info("WARN  " + warning)
    out.info("ok    added %d entries, skipped %d already here" % (merged["added"], merged["skipped"]))
    return OK if merged["added"] else NOTHING


def import_readings(a, out):
    """Temperature readings kept by hand (docs/ag_science/soil_temp.md's layout)."""
    with open(a.file, newline="", encoding="utf-8") as file:
        header = next(csv.reader(file), [])
    if [column.strip() for column in header] != journal.READINGS_CSV_HEADER:
        out.err("garden: %s isn't in the readings layout (%s): see docs/ag_science/soil_temp.md"
                % (a.file, ",".join(journal.READINGS_CSV_HEADER)))
        return ERROR
    if a.dry_run:
        out.info("Would import the readings in %s (rows already here are skipped)." % a.file)
        return OK
    connection = db.connect(db.data_dir(a.data_dir))
    try:
        merged = journal.import_readings_csv(connection, a.file, recorded_by=identity.default_name())
    finally:
        connection.close()
    out.info("ok    added %d readings, skipped %d already here" % (merged["added"], merged["skipped"]))
    return OK if merged["added"] else NOTHING
