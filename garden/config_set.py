"""`garden config set KEY VALUE`: change one setting in garden.toml (validated; --dry-run shows it only).

A frost date change moves the plan: the anchors on Settings move, and with them every planting counted from them.
The command shows which plantings move and asks before writing (--yes to skip the question, --dry-run to only look).
Plantings already in the ground (with an actual planting date) stay where they are."""
import os

from . import config, db, reanchor
from .cli import OK, NOTHING, confirm

TARGET, NAME, HELP = "config", "set", "change one setting (validated); frost dates move the plan"


def add_arguments(parser):
    parser.add_argument("key", metavar="KEY")
    parser.add_argument("value", metavar="VALUE", help="lists: comma-separated, e.g. 5,7,10")


def run(args, out):
    config_path, config_data = config.locate(args.data_dir)
    new_value = config.convert(args.key, args.value)

    old_value = config.get(config_data, args.key)
    if old_value == new_value:
        out.info("%s is already %s." % (args.key, config._val(new_value)))
        return NOTHING

    return change_site_settings(args, out, config_path, config_data, {args.key: new_value})


def change_site_settings(args, out, config_path, config_data, new_values):
    """Show what the new values do to the plan, ask when plantings move, then write. Shared with `config zone`."""
    data_folder = os.path.join(os.path.dirname(config_path), config.get(config_data, "paths.data") or "data")
    has_plan = os.path.exists(db.db_path(data_folder))

    if not has_plan:
        return write_settings_only(args, out, config_path, config_data, new_values)

    connection = db.connect(data_folder)
    try:
        report = reanchor.preview(connection, config_data, new_values)
        for line in reanchor.describe(report):
            out.info(line)

        if args.dry_run:
            return OK
        if report.moves_anything and not confirm(args, out, "Move the plan and write %s" % config_path):
            return NOTHING

        written = reanchor.apply(connection, data_folder, config_path, config_data, report)
    finally:
        connection.close()

    for relative_path in written:
        out.detail("wrote " + os.path.join(data_folder, relative_path))
    out.info("Saved." + (" The plan moved; `garden sheet build` brings the workbook up to date."
                         if report.moves_anything else ""))
    return OK


def write_settings_only(args, out, config_path, config_data, new_values):
    """A garden.toml without a plan database (yet): record the values, nothing to move."""
    for key, new_value in new_values.items():
        old_value = config.get(config_data, key)
        out.info("%s: %s -> %s" % (key, config._val(old_value) if old_value is not None else "(not set)",
                                   config._val(new_value)))
    if args.dry_run:
        return OK
    for key, new_value in new_values.items():
        config.set_(config_data, key, new_value)
    config.write(config_path, config_data)
    return OK
