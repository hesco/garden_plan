"""`garden config paths [NAME] [--json]`: where garden looks for things on this computer, and what it recommends.

Without a name it shows the platform, the program (code) folder, the data folder in use and the rule that chose it,
the garden (workspace) and its garden.toml, the per-user file that remembers your default garden, and the locations
recommended for this platform (`garden init` proposes them).

With a NAME it prints that one path and nothing else, so a script or a test never parses the layout above (#208):

    garden config paths data          # /home/you/Documents/garden_plans/backyard/data
    garden config paths --json        # every name and path, as one JSON object

A path that doesn't exist yet is still printed, with a warning on stderr that says the next step. A name with no
path at all here (workspace, when no garden is found) prints nothing, warns with the next step, and exits 3.
"""
import json
import os
import sys

from . import config, paths, upgrade
from .cli import NOTHING, OK, USAGE, paint

TARGET, NAME, HELP = "config", "paths", "where garden finds the program, your garden and its data"

# name -> what it is, for --help and for an unknown name. Short, and unique (the maintainer, 2026-12-11, #208 Q1).
NAMES = {
    "platform": "this computer's platform: linux, macos or windows (not a path)",
    "code": "the program's folder (a checkout, or an install)",
    "data": "the data folder in use: your garden's data/",
    "data_local": "your own plan inside it: data/local/ (the database, and the plan's text)",
    "journal": "the garden log's text: data/local/journal/ (garden save writes it, #154)",
    "workspace": "your garden's folder: garden.toml, data/",
    "gardens": "where your gardens live, one folder each (garden init NAME makes one there)",
    "user_config": "the file that remembers your default garden",
    "cache": "downloads garden can fetch again; safe to delete",
    "backups": "where garden upgrade backup writes (upgrade.backup_dir)",
    "recommended_gardens": "where your gardens belong on this platform: Documents/garden_plans",
    "recommended_workspace": "where garden init puts a garden you don't name",
    "recommended_code": "where an install puts the program",
    "recommended_launcher": "where an install puts the garden command",
    "recommended_user_config": "where the default-garden file belongs on this platform",
}


def add_arguments(p):
    p.add_argument("name", nargs="?", metavar="NAME",
                   help="print only this path: " + ", ".join(NAMES))
    p.add_argument("--json", action="store_true", help="every name and its path, as one JSON object")
    p.add_argument("--os", choices=["linux", "macos", "windows"], help="show the recommendations for another platform")


def named_paths(data_dir_arg=None, osname=None):
    """{name: {"path": str or None, "missing": the next step when the path doesn't exist yet, else None}}, in the
    order of NAMES. The data folder's entry also carries "chosen_by", the rule that chose it."""
    data, workspace, how = paths.resolve(data_dir_arg)
    user_config = paths.user_config_file()
    cache = paths.user_cache_dir()
    local = os.path.join(data, "local")
    backups = upgrade.backup_dir(garden_backup_setting(data_dir_arg))
    no_garden = ("no garden found here (no garden.toml at or above this folder, no GARDEN_HOME, no default garden). "
                 "Next: `garden init` makes one; or cd into your garden; or pass --data-dir")

    found = {
        "platform": (paths.system(), None),
        "code": (paths.code_root(), None),
        "data": (data, None if os.path.isdir(data) else "it doesn't exist yet. Next: `garden init` makes a garden"),
        "data_local": (local, None if os.path.isdir(local) else
                       "it doesn't exist yet. Next: once there's a garden (`garden init`), your first `garden plant "
                       "enable` or `garden save` makes it"),
        "journal": (os.path.join(local, "journal"), None if os.path.isdir(os.path.join(local, "journal")) else
                    "it doesn't exist yet. Next: `garden log TYPE` records an entry, and `garden save` writes the "
                    "log's text there"),
        "workspace": (workspace, None if workspace else no_garden),
        "gardens": (paths.gardens_dir(), None if os.path.isdir(paths.gardens_dir()) else
                    "it doesn't exist yet. Next: `garden init NAME` makes your first garden there"),
        "user_config": (user_config, None if os.path.exists(user_config) else
                        "it isn't written yet. Next: `garden init` writes it when it remembers your default garden"),
        "cache": (cache, None if os.path.isdir(cache) else
                  "it doesn't exist yet: garden makes it the first time it downloads something (`garden site build`)"),
        "backups": (backups, None if os.path.isdir(backups) else
                    "it doesn't exist yet: the first backup makes it (`garden upgrade backup`)"),
    }
    for name, (path, _what) in paths.recommend(osname).items():
        found["recommended_" + name] = (path, None)     # proposals: not expected to exist yet

    named = {name: {"path": found[name][0], "missing": found[name][1]} for name in NAMES}
    named["data"]["chosen_by"] = how
    if how.startswith("none found"):                     # no garden found, so ./data is what's used (#209)
        named["data"]["missing"] = no_garden
    return named


def garden_backup_setting(data_dir_arg):
    """upgrade.backup_dir from the garden's garden.toml, or None."""
    try:
        _, settings = config.locate(data_dir_arg)
    except Exception:
        return None
    return config.get(settings, "upgrade.backup_dir", None)


def report(data_dir_arg=None, osname=None):
    """{'in use': [(label, value)], 'recommended': [(label, path, what)]}: the layout without a name."""
    data, ws, how = paths.resolve(data_dir_arg)
    uc = paths.user_config_file()
    use = [("platform", paths.system()),
           ("program (code)", paths.code_root()),
           ("data folder", "%s   [%s]%s" % (data, how, "" if os.path.isdir(data) else "  (does not exist)")),
           ("garden (workspace)", ws or "(none: no garden.toml)"),
           ("default garden file", "%s%s" % (uc, "" if os.path.exists(uc) else "  (not written yet)")),
           ("cache (downloads)", paths.user_cache_dir())]
    rec = [(k, v[0], v[1]) for k, v in paths.recommend(osname).items()]
    return {"in use": use, "recommended": rec}


def run(a, out):
    if a.json:
        named = named_paths(a.data_dir, a.os)
        print(json.dumps({name: entry["path"] for name, entry in named.items()}, indent=2))
        return OK

    if a.name:
        entry = named_path(a.name, a.data_dir, a.os)
        if entry is None:
            out.err("garden config paths: no path named %r. The names:\n%s"
                    % (a.name, "\n".join("  %-24s %s" % (name, what) for name, what in NAMES.items())))
            return USAGE

        # One path alone on stdout, for scripts; on stderr, a warning with the next step when it doesn't exist
        # yet (#208 Q2).
        if entry["path"]:
            print(entry["path"])
        sys.stdout.flush()
        if entry["missing"]:
            warning = "WARN  %s: %s" % (a.name, entry["missing"])
            print(paint(warning, "warn") if out.error_color else warning, file=sys.stderr)
        return OK if entry["path"] else NOTHING

    r = report(a.data_dir, a.os)
    print("In use:")
    for k, v in r["in use"]:
        print("  %-20s %s" % (k, v))
    print("Recommended%s:" % (" for " + a.os if a.os else ""))
    for k, v, what in r["recommended"]:
        print("  %-20s %s\n  %-20s   %s" % (k, v, "", what))
    return OK


def named_path(name, data_dir=None, osname=None):
    """{"path", "missing"} for one of NAMES, or None for a name that isn't one: what `garden config paths NAME`
    shows."""
    if name not in NAMES:
        return None
    return named_paths(data_dir, osname)[name]
