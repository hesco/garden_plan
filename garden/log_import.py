"""`garden log import FILE`: merge entries made elsewhere (a phone, another computer: `garden log export`) into
this garden's log (#154). Entries already here, by id, are skipped, so importing a file twice changes nothing (Q4,
Q6); each entry keeps the source it was made on (or, if it has none, the file's name).

A .csv file in the layout of docs/ag_science/soil_temp.md (date, time, where, depth_in, temperature, unit, note: the
readings kept by hand before garden took them) comes in as soil-temp and air-temp entries."""
import csv
import json
import os

from . import db, identity, journal
from .cli import ERROR, NOTHING, OK

TARGET, NAME, HELP = "log", "import", "merge entries from another device (ids already here are skipped)"


def add_arguments(p):
    p.add_argument("file", metavar="FILE", help="a garden log export (JSON), or temperature readings (.csv, "
                                                "docs/ag_science/soil_temp.md's layout)")


def run(a, out):
    if a.file.lower().endswith(".csv"):
        return import_readings(a, out)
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
