"""`garden site lookup ZIP`: zone, latitude and frost dates for a US postal code, from the offline tables (#8).
Changes nothing; `garden config zone` writes the values into your garden."""
from . import site
from .db import GardenError
from .cli import OK

TARGET, NAME, HELP = "site", "lookup", "zone, latitude and frost dates for a US postal code (changes nothing)"


def add_arguments(p):
    p.add_argument("postal", metavar="ZIP")
    p.add_argument("--probability", metavar="PCT", default="30", help="frost-date probability: 10, 30 (default) or 50")


def run(a, out):
    if not site.available():
        raise GardenError(site.missing_note())
    try:
        r = site.lookup(a.postal, a.probability)
    except ValueError as e:
        raise GardenError(str(e))
    if not r:
        raise GardenError("%s is not in the postal-code tables" % a.postal)
    for k in ("zip", "zone", "latitude", "longitude", "frost", "occ32", "last_spring_frost", "first_fall_frost", "probability",
              "station", "station_name", "distance_km", "station_elevation_m", "source"):
        print("%-18s %s" % (k, "" if r[k] is None else r[k]))
    out.info(site.PROBABILITY_NOTE % r["probability"])
    return OK
