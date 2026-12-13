"""`garden data codes`: every short code (#229): `s` codes ship with garden's reference data, `u` codes are your
own. Codes are given as they're needed (by `garden find`, `garden plant templates` and `list`); `--assign` gives one
now to everything without. `--system` is for garden's own shipped data (data/crops/codes.csv in the repository)."""
import json

from . import codes, db
from .cli import OK

TARGET, NAME, HELP = "data", "codes", "every short code for a variety or planting (s: shipped, u: yours)"


def add_arguments(p):
    p.add_argument("--assign", action="store_true", help="give a code now to every variety and planting without one")
    p.add_argument("--system", action="store_true",
                   help="with --assign: system (s) codes, for garden's own shipped data (maintainers)")
    p.add_argument("--json", action="store_true", help="as JSON")


def run(a, out):
    connection = db.connect(db.data_dir(a.data_dir), readonly=not a.assign or a.dry_run)
    try:
        if a.assign and not a.dry_run:
            given = codes.ensure(connection, "s" if a.system else "u")
            out.info("ok    %d code(s) given" % len(given))
        found = codes.all_codes(connection)
    finally:
        connection.close()
    if a.json:
        print(json.dumps(found, indent=2))
        return OK
    for code in found:
        out.info("%-6s %-9s %s" % (code["code"], code["kind"], code["name"]))
    return OK
