"""`garden seed apply RECORD.json [RECORD.json ...]`: add records' vendor, dated prices and variety to the database.

Give one or several records for the SAME variety (from different vendors, say). The variety is named "Crop 'Cultivar'"
from the first page unless --name says otherwise (required for Amazon and other marketplaces). Values the pages do not
give come from the crop's generic profile (--base VARIETY to choose it) and are labelled estimated. An existing variety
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


def apply(args, out, record_paths):
    """Apply records and report; shared with `garden seed add`."""
    records = [seed.read_record(path) for path in record_paths]
    data_folder = db.data_dir(args.data_dir)
    connection = db.connect(data_folder)
    try:
        if args.dry_run:
            variety = seed.variety_name(records, args.name)
            out.info("Would apply %d record(s) as %s." % (len(records), variety))
            return OK
        report = seed.apply_records(connection, records, paths.crop_reference(data_folder), name=args.name,
                                    base=args.base, update=args.update, data_folder=data_folder)
        skipped = model.refresh_unless_no_plan(connection)
    finally:
        connection.close()

    for line in report.lines():
        out.info(line)
    if skipped:
        out.info("Note: %s. The seed data above is saved." % skipped)
    out.info("Next: `garden seed fill --variety \"%s\"` for remaining blanks, `garden plant enable \"%s\"`, "
             "`garden data dump`." % (report.variety, report.variety))
    return OK


def run(args, out):
    for path in args.records:
        if not os.path.isfile(path):
            raise GardenError("record file not found: %s" % os.path.abspath(path))
    return apply(args, out, args.records)
