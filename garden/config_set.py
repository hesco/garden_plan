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
    preview = preview_settings_change(config_path, config_data, new_values)
    print_preview(preview, out)

    if args.dry_run:
        return OK
    if preview["moves_anything"] and not confirm(args, out, "Move the plan and write %s" % config_path):
        return NOTHING

    written = apply_settings_change(config_data, preview)
    print_saved(preview, written, out)
    return OK


def preview_settings_change(config_path, config_data, new_values):
    """What changing these settings does, before anything is written, for any client to show (and, when plantings
    move, to ask about) before apply_settings_change. new_values: {dotted key: validated value} (config.convert).

    Returns {"config_path", "data_folder", "changes": [{"key", "old", "new"}], "plan": the reanchor report, or None
    for a garden without a plan database yet, "moves_anything"}."""
    data_folder = os.path.join(os.path.dirname(config_path), config.get(config_data, "paths.data") or "data")
    changes = [{"key": key, "old": config.get(config_data, key), "new": new_value}
               for key, new_value in new_values.items()]

    plan_report = None
    if os.path.exists(db.db_path(data_folder)):
        connection = db.connect(data_folder)
        try:
            plan_report = reanchor.preview(connection, config_data, new_values)
        finally:
            connection.close()

    return {"config_path": config_path,
            "data_folder": data_folder,
            "changes": changes,
            "plan": plan_report,
            "moves_anything": bool(plan_report and plan_report.moves_anything)}


def apply_settings_change(config_data, preview):
    """Write a change preview_settings_change described: garden.toml and, with a plan, the anchors and the plantings
    counted from them. Returns the plan's text files rewritten (relative to the data folder)."""
    if preview["plan"] is None:
        for change in preview["changes"]:
            config.set_(config_data, change["key"], change["new"])
        config.write(preview["config_path"], config_data)
        return []

    connection = db.connect(preview["data_folder"])
    try:
        return reanchor.apply(connection, preview["data_folder"], preview["config_path"], config_data, preview["plan"])
    finally:
        connection.close()


def print_preview(preview, out):
    if preview["plan"] is not None:
        for line in reanchor.describe(preview["plan"]):
            out.info(line)
        return

    for change in preview["changes"]:
        old_text = config._val(change["old"]) if change["old"] is not None else "(not set)"
        out.info("%s: %s -> %s" % (change["key"], old_text, config._val(change["new"])))


def print_saved(preview, written, out):
    if preview["plan"] is None:
        return

    for relative_path in written:
        out.detail("wrote " + os.path.join(preview["data_folder"], relative_path))
    out.info("Saved." + (" The plan moved; `garden sheet build` brings the workbook up to date."
                         if preview["moves_anything"] else ""))
