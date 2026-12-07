"""`garden plant rollover YEAR [DIR] [--all] [--include-perennials]`: carry this plan into a new garden for YEAR.

The new garden gets this garden's answers (garden.toml, with the new year), its shared data with your corrections,
and its enabled plantings with anchors moved by the years between (LSF27 -> LSF28), status "planned", no planted
dates. Perennials already in their bags keep growing and are not planted again (--include-perennials to carry them
too); --all carries the disabled recommendations as well. DIR defaults to a folder beside this garden named for the
year (garden_plan_2028). This garden is not changed."""
import os

from . import db, paths, rollover
from .cli import OK
from .db import GardenError

TARGET, NAME, HELP = "plant", "rollover", "carry this plan into a new garden for next year"


def add_arguments(parser):
    parser.add_argument("year", type=int, metavar="YEAR")
    parser.add_argument("dir", metavar="DIR", nargs="?", help="where the new garden goes")
    parser.add_argument("--all", action="store_true", help="also the disabled (bags 0) recommendations")
    parser.add_argument("--include-perennials", action="store_true", help="plant the perennials again too")
    parser.add_argument("--make-default", action="store_true", help="make the new garden your default one")


def default_target(data_folder, year):
    workspace_folder = paths._ws_of(data_folder) or os.path.dirname(os.path.abspath(data_folder))
    return os.path.join(os.path.dirname(workspace_folder), "garden_plan_%d" % year)


def run(a, out):
    root = db.data_dir(a.data_dir)
    target = os.path.abspath(os.path.expanduser(a.dir or default_target(root, a.year)))
    if os.path.exists(os.path.join(target, paths.CONFIG_NAME)):
        raise GardenError("%s is already a garden" % target)
    if a.dry_run:
        out.info("Would make the %d garden in %s from %s." % (a.year, target, root))
        return OK
    result = rollover.rollover(root, target, a.year, all_rows=a.all, include_perennials=a.include_perennials,
                               set_default=a.make_default)
    out.info("Made the %d garden in %s from the %d plan: %d planting row(s) carried, status planned."
             % (result["year"], result["target"], result["from_year"], result["carried"]))
    if result["perennials_left"]:
        out.info("Left in their bags (perennials keep growing): %s" % "; ".join(result["perennials_left"]))
    out.info("Next: cd %s, then `garden plant list --dates` and `garden sheet build`." % result["target"])
    return OK
