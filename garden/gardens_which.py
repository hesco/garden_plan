"""`garden gardens which [--json]`: the garden a command run here would use, and why (#211)."""
import json

from . import gardens
from .cli import NOTHING, OK

TARGET, NAME, HELP = "gardens", "which", "the garden a command run here would use, and why"


def add_arguments(p):
    p.add_argument("--json", action="store_true", help="as JSON")


def run(a, out):
    found = gardens.which(a.data_dir)
    if a.json:
        print(json.dumps(found, indent=2))
        return OK if found["folder"] else NOTHING
    if not found["folder"]:
        out.info("No garden here (%s). Next: `garden gardens open NAME`, cd into a garden, or `garden gardens init "
                 "NAME`." % found["chosen_by"])
        return NOTHING
    shown = found["name"] or found["folder"]
    if found["display_name"] and found["display_name"] != shown:
        shown += ' ("%s")' % found["display_name"]
    print("%s  %s" % (shown, found["folder"]))
    out.info("  chosen by: %s" % found["chosen_by"])
    return OK
