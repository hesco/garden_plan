"""`garden upgrade backups [--purge] [--keep N] [--all-gardens]`: list the upgrade backups, and clear out old ones.

Backups live in upgrade.backup_dir (default ~/.backups/garden/), one folder per day; their names say which garden,
version and schema each holds, so the list comes from the names alone (#151 Q4). --purge removes all but the newest
--keep sets (default 3) of each garden, after asking; files garden didn't name are never touched."""
from . import cli, db, upgrade
from .cli import OK, NOTHING
from .upgrade_backup import configured_backup_dir

TARGET, NAME, HELP = 'upgrade', 'backups', "list the upgrade backups; --purge clears out all but the newest few"
DEFAULT_KEEP = 3


def add_arguments(p):
    p.add_argument("--backup-dir", metavar="DIR", help="the backup folder (default: upgrade.backup_dir, else "
                                                       "~/.backups/garden)")
    p.add_argument("--all-gardens", action="store_true", help="every garden's backups, not only this garden's")
    p.add_argument("--purge", action="store_true", help="remove all but the newest --keep sets of each garden "
                                                        "(asks first; --yes to skip the question)")
    p.add_argument("--keep", type=int, default=DEFAULT_KEEP, metavar="N",
                   help="with --purge: how many of each garden's newest backup sets to keep (default %d)"
                        % DEFAULT_KEEP)


def megabytes(count):
    return "%.1f MB" % (count / 1e6)


def run(a, out):
    folder = upgrade.backup_dir(configured_backup_dir(a))
    garden = None if a.all_gardens else upgrade.garden_name(db.data_dir(a.data_dir))
    entries = upgrade.list_backups(folder, garden)
    whose = "all gardens" if a.all_gardens else "garden %s" % garden
    if not entries:
        out.info("No backups of %s in %s." % (whose, folder))
        return NOTHING

    sets = upgrade.backup_sets(entries)
    out.info("%d backup set(s) of %s in %s, %s:" % (len(sets), whose, folder,
                                                    megabytes(sum(entry["bytes"] for entry in entries))))
    for backup_set in sets:
        first = backup_set[0]
        out.info("  %s %s:%s:%s  %-12s garden %s, schema %d  (%s)" % (
            first["day"], first["time"][:2], first["time"][2:4], first["time"][4:], first["garden"],
            first["version"], first["schema"], megabytes(sum(entry["bytes"] for entry in backup_set))))
        for entry in sorted(backup_set, key=lambda entry: entry["kind"]):
            out.info("      " + entry["path"])

    if not a.purge:
        return OK

    doomed = upgrade.backups_to_purge(entries, max(0, a.keep))
    if not doomed:
        out.info("Nothing to purge: no garden has more than %d set(s)." % a.keep)
        return NOTHING
    what = "Remove %d file(s), %s, keeping the newest %d set(s) of each garden" % (
        len(doomed), megabytes(sum(entry["bytes"] for entry in doomed)), a.keep)
    if a.dry_run:
        out.info("Would " + what[0].lower() + what[1:] + ".")
        return OK
    if not cli.confirm(a, out, what):
        return NOTHING
    freed = upgrade.remove_backups(doomed)
    out.info("ok    removed %d file(s), freed %s." % (len(doomed), megabytes(freed)))
    return OK
