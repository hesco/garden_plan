"""`garden gardens list [--json]`: your gardens, marking the one open in this shell and the default (#211)."""
import json

from . import gardens, paths
from .cli import NOTHING, OK

TARGET, NAME, HELP = "gardens", "list", "your gardens: the one open in this shell (*), the default, each one's zone"
DEFAULT = True                       # `garden gardens` alone lists them


def add_arguments(p):
    p.add_argument("--json", action="store_true", help="the list as JSON, for scripts and the GUI")


def run(a, out):
    found = gardens.all_gardens()
    if getattr(a, "json", False):
        print(json.dumps(found, indent=2))
        return OK
    if not found:
        out.info("No gardens yet. Next: `garden gardens init NAME` makes one (in %s)." % paths.gardens_dir())
        return NOTHING
    width = max(len(garden["name"]) for garden in found)
    for garden in found:
        marks = ("*" if garden["open"] else " ")
        notes = []
        if garden["display_name"] != garden["name"]:
            notes.append('"%s"' % garden["display_name"])
        if garden["zone"]:
            notes.append("zone %s" % garden["zone"])
        if garden["default"]:
            notes.append("default")
        if not garden["exists"]:
            notes.append("MISSING: no garden.toml there")
        print("%s %-*s  %s%s" % (marks, width, garden["name"], garden["folder"],
                                 "   (%s)" % ", ".join(notes) if notes else ""))
    if any(garden["open"] for garden in found):
        out.info("\n(* open in this shell; garden gardens close closes it.)")
    else:
        out.info("\n(Open one in this shell: garden gardens open NAME.)")
    return OK
