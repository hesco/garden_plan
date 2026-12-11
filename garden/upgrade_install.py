"""`garden upgrade install [--version V] [--source S]`: back up, install a version, and bring the garden along (#151).

An upgrade: back up (upgrade.backup_dir), switch the code, then the new code migrates the database, brings in the
project's newer shared data (your own changes kept and listed), loads it and runs doctor. A downgrade (#151 Q4)
warns and asks, backs up, then loads the garden's text into a fresh database with the older code. A checkout with
local changes or on another branch is left alone, with a git recipe (#151 Q5); a Debian package is apt's."""
import os
import shutil

from . import cli, db, dataops, upgrade, upgrading
from .cli import OK, NOTHING, PROBLEMS
from .upgrade_backup import configured_backup_dir
from .upgrade_download import channel_setting

TARGET, NAME, HELP = 'upgrade', 'install', "back up, install a version (default the latest), and bring the garden along"
ACCEPTABLE = (0, 3)                     # 3: nothing to do (no migration due, say)


def add_arguments(p):
    p.add_argument("--version", metavar="V", help="the version to install (default: the latest newer one); an older "
                                                  "one is a downgrade, which asks first")
    p.add_argument("--source", metavar="URL_OR_PATH", help="where to get it (default: as garden upgrade check)")
    p.add_argument("--backup-dir", metavar="DIR", help="where the backup goes (default: upgrade.backup_dir)")


def run(a, out):
    root = db.data_dir(a.data_dir)
    planned = upgrading.plan(a.version, a.source, channel_setting(a))
    if not planned["target"] or planned["direction"] == "none":
        out.info(planned["why"] or planned["note"])
        return NOTHING
    if not planned["movable"]:
        out.info("WARN  garden %s is available, but %s: left alone." % (planned["target"], planned["why"]))
        if planned["recipe"]:
            out.info("To keep your work and install it:")
            for line in planned["recipe"]:
                out.info("  " + line)
        return NOTHING

    code_root = upgrade.CODE_ROOT
    out.info("garden %s -> %s (%s; %s, from %s)" % (planned["current"], planned["target"],
                                                     "an upgrade" if planned["direction"] == "upgrade" else "a downgrade",
                                                     planned["kind"], planned["source"]))
    if planned["direction"] == "downgrade":
        out.info("WARN  a downgrade: the database can't be migrated backwards, so the garden's text is loaded into a "
                 "fresh database by the older version. Everything is backed up first.")
    if a.dry_run:
        out.info("Would back up, download, switch the code, then %s." % ", ".join(
            name for name, _ in (upgrading.upgrade_steps("SNAPSHOT") if planned["direction"] == "upgrade"
                                 else upgrading.downgrade_steps())))
        return OK
    if not cli.confirm(a, out, "Install garden %s" % planned["target"]):
        return NOTHING

    got = upgrading.download(planned["target"], planned["kind"], planned["source"], code_root)
    if got["verified"] is None and got["note"] and planned["kind"] != "git":
        out.info("WARN  " + got["note"])
        if not cli.confirm(a, out, "Install the unverified download"):
            return NOTHING

    saved = upgrade.backup(root, configured_backup_dir(a), reason="before-" + planned["direction"])
    out.info("ok    backed up: %s" % (saved["database"] or saved["text"]))

    snapshot = upgrading.snapshot_shipped(code_root)
    if planned["direction"] == "downgrade" and os.path.exists(db.db_path(root)):
        dataops.dump_text(root)                                       # the text the older version will load
    try:
        if planned["kind"] == "git":
            upgrading.switch_checkout(code_root, planned["target"])
        else:
            previous = upgrading.switch_tarball(code_root, got["where"])
            out.info("ok    the previous copy is kept as %s" % previous)
        out.info("ok    the code is now garden %s" % planned["target"])

        if planned["direction"] == "downgrade" and os.path.exists(db.db_path(root)):
            os.replace(db.db_path(root), db.db_path(root) + ".before-downgrade")
        steps = (upgrading.upgrade_steps(snapshot) if planned["direction"] == "upgrade"
                 else upgrading.downgrade_steps())
        for name, arguments in steps:
            status, output = upgrading.new_garden_command(code_root, root, *arguments)
            if status not in ACCEPTABLE and not (arguments[0] == "doctor" and status == PROBLEMS):
                out.info("FAIL  %s (garden %s): exit %d" % (name, " ".join(arguments), status))
                for line in output.splitlines()[-12:]:
                    out.info("      " + line)
                return failed(out, root, planned, saved, code_root, a)
            out.info("ok    " + name)
            if "refresh-shared" in arguments:
                for line in output.splitlines():
                    if line.startswith(("ok", "WARN")):
                        out.info("      " + line)
            if arguments[0] == "doctor":
                for line in output.splitlines():
                    if line.startswith(("WARN", "FAIL")):
                        out.info("      " + line)
    finally:
        shutil.rmtree(snapshot, ignore_errors=True)

    out.info("Done: garden %s. Your backup: %s" % (planned["target"], saved["database"] or saved["text"]))
    return OK


def failed(out, root, planned, saved, code_root, a):
    """Say how to get back: the backup, and (a downgrade) the backups made with the older schema."""
    out.info("Your garden as it was is backed up: %s" % (saved["database"] or saved["text"]))
    if planned["direction"] == "downgrade":
        status, output = upgrading.new_garden_command(code_root, root, "data", "schema")
        older = [entry for entry in upgrading.backups_with_schema(root, schema_number(output),
                                                                  configured_backup_dir(a))]
        if older:
            out.info("Backups made with garden %s's schema, newest first (copy one to %s):"
                     % (planned["target"], db.db_path(root)))
            for path in older[:5]:
                out.info("  " + path)
    out.info("To go back to garden %s: garden upgrade install --version %s" % (planned["current"], planned["current"]))
    return PROBLEMS


def schema_number(output):
    """The schema version in `garden data schema`'s output (its first number), or -1."""
    import re
    found = re.search(r"(\d+)", output or "")
    return int(found.group(1)) if found else -1
