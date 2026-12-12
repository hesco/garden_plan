"""`garden gardens add FOLDER [--name NAME]`: put a garden you already have in your list (#211)."""
from . import gardens
from .cli import OK

TARGET, NAME, HELP = "gardens", "add", "put a garden folder you already have in your list"


def add_arguments(p):
    p.add_argument("folder", metavar="FOLDER", help="a garden's folder (it holds garden.toml)")
    p.add_argument("--name", help="its name in the list (default: its own name, made URL-safe)")


def run(a, out):
    name = gardens.add(a.folder, a.name)
    out.info("ok    %s is in your gardens. Open it: garden gardens open %s" % (name, name))
    return OK
