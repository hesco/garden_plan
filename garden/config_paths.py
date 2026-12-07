"""`garden config paths`: where garden looks for things on this computer, and what it recommends.

Shows the platform, the program (code) folder, the data folder in use and the rule that chose it, the garden
(workspace) and its garden.toml, the per-user file that remembers your default garden, and the locations
recommended for this platform (`garden init` proposes them)."""
import os
from . import paths
from .cli import OK

TARGET, NAME, HELP = "config", "paths", "where garden finds the program, your garden and its data"


def add_arguments(p):
    p.add_argument("--os", choices=["linux", "macos", "windows"], help="show the recommendations for another platform")


def report(data_dir_arg=None, osname=None):
    """{'in use': [(label, value)], 'recommended': [(label, path, what)]}"""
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
    r = report(a.data_dir, a.os)
    print("In use:")
    for k, v in r["in use"]:
        print("  %-20s %s" % (k, v))
    print("Recommended%s:" % (" for " + a.os if a.os else ""))
    for k, v, what in r["recommended"]:
        print("  %-20s %s\n  %-20s   %s" % (k, v, "", what))
    return OK
