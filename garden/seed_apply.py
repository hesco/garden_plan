"""`garden seed apply RECORD.json [RECORD.json ...]`: add records' vendor, dated prices and variety to the database.

Give one or several records for the SAME variety (from different vendors, say). The variety is named "Crop 'Cultivar'"
from the first page unless --name says otherwise (required for Amazon and other marketplaces). Values the pages do not
give come from the crop's generic profile (--base VARIETY to choose it) and are labeled estimated. An existing variety
is left alone unless --update. The workbook is not touched: `garden sheet build` makes it from the database."""
import os

from . import db, model, paths, seed
from .cli import OK
from .db import GardenError

TARGET, NAME, HELP = "seed", "apply", "add records' vendor, prices and variety to the database"


def add_arguments(parser):
    parser.add_argument("records", metavar="RECORD", nargs="+", help="record .json files from `garden seed fetch`")
    add_apply_options(parser)


def add_apply_options(parser):
    parser.add_argument("--name", metavar="VARIETY", help="the variety's name, e.g. \"Arugula 'Wild Rocket'\"")
    parser.add_argument("--base", metavar="VARIETY", help="take values the pages lack from this variety")
    parser.add_argument("--update", action="store_true", help="refresh an existing variety from these pages")


def apply_record_files(data_folder, record_paths, name=None, base=None, update=False):
    """Add the records' vendor, dated prices, photos and variety to the garden's database (seed.apply_records), then
    bring the plan's calculations up to date. Returns {"report": seed.ApplyReport, "variety": its name,
    "not_refreshed": why the plan wasn't recalculated (no plan yet), or None}."""
    records = [seed.read_record(path) for path in record_paths]
    connection = db.connect(data_folder)
    try:
        report = seed.apply_records(connection, records, paths.crop_reference(data_folder), name=name, base=base,
                                    update=update, data_folder=data_folder)
        not_refreshed = model.refresh_unless_no_plan(connection)
    finally:
        connection.close()
    return {"report": report, "variety": report.variety, "not_refreshed": not_refreshed}


def variety_for(record_paths, name=None):
    """The variety these records would be applied as (a dry run): --name, else "Crop 'Cultivar'" from the first."""
    return seed.variety_name([seed.read_record(path) for path in record_paths], name)


def print_applied(applied, out):
    for line in applied["report"].lines():
        out.info(line)
    if applied["not_refreshed"]:
        out.info("Note: %s. The seed data above is saved." % applied["not_refreshed"])
    out.info("Next: `garden seed fill --variety \"%s\"` for remaining blanks, `garden plant enable \"%s\"`, "
             "`garden data dump`." % (applied["variety"], applied["variety"]))


def run(args, out):
    for path in args.records:
        if not os.path.isfile(path):
            raise GardenError("record file not found: %s" % os.path.abspath(path))

    if args.dry_run:
        out.info("Would apply %d record(s) as %s." % (len(args.records), variety_for(args.records, args.name)))
        return OK

    applied = apply_record_files(db.data_dir(args.data_dir), args.records, args.name, args.base, args.update)
    print_applied(applied, out)
    return OK
