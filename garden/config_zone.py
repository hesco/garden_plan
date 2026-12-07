"""`garden config zone`: look up zone, latitude and frost dates from the postal code (US; offline tables, #8).

Shows what would change in garden.toml and asks before writing (--yes to skip, --dry-run to only show).
--postal CODE uses (and saves) another postal code; --probability 10|30|50 another frost-date probability.
Frost dates: 50 = the median date; 30 = the threshold the Old Farmer's Almanac uses (default); 10 = the most cautious.
Like `config set`, this records the new site values; it does not yet move the dates of an existing plan."""
from . import config, site
from .db import GardenError
from .cli import OK, NOTHING, confirm

TARGET, NAME, HELP = "config", "zone", "look up zone, latitude and frost dates from the postal code"


def add_arguments(p):
    p.add_argument("--postal", metavar="CODE", help="use this postal code (and save it)")
    p.add_argument("--probability", metavar="PCT", help="frost-date probability: 10, 30 or 50 (and save it)")


def changes(data, postal=None, probability=None):
    """(lookup result, {key: (old, new)}) for a garden's settings; GardenError when nothing can be looked up."""
    postal = config.convert("site.postal_code", postal) if postal else config.get(data, "site.postal_code")
    prob = config.convert("site.frost_probability", probability) if probability is not None else \
        config.get(data, "site.frost_probability", config.KEYS["site.frost_probability"][1])
    if not postal:
        raise GardenError("No postal code; pass --postal CODE (or `garden config set site.postal_code CODE`).")
    if (config.get(data, "site.country") or "US").upper() != "US":
        raise GardenError("Postal-code lookup covers the US only; set the site values with `garden config set`.")
    if not site.available():
        raise GardenError(site.missing_note())
    r = site.lookup(postal, prob)
    if not r:
        raise GardenError("%s is not in the postal-code tables (PO-box and single-building ZIP codes have no area); "
                          "try a neighbouring code or set the values with `garden config set`." % postal)
    new = {"site.postal_code": postal, "site.frost_probability": prob, **site.config_values(r)}
    diff = {}
    for k, v in new.items():
        old = config.get(data, k)
        if old != v:
            diff[k] = (old, v)
    return r, diff


def run(a, out):
    path, data = config.locate(a.data_dir)
    r, diff = changes(data, a.postal, a.probability)
    out.info("Postal code %s: %s." % (r["zip"], site.describe(r, metric=config.get(data, "units.system") == "metric")))
    out.info(site.PROBABILITY_NOTE % r["probability"])
    if not diff:
        out.info("garden.toml already has these values.")
        return NOTHING
    for k, (old, new) in diff.items():
        out.info("  %s: %s -> %s" % (k, config._val(old) if old is not None else "(not set)", config._val(new)))
    if a.dry_run:
        return OK
    if not confirm(a, out, "Write these to %s" % path):
        return NOTHING
    for k, (_, new) in diff.items():
        config.set_(data, k, new)
    config.write(path, data)
    out.info("Saved. The plan's Settings dates are not recalculated from this yet; `garden init` writes them for a "
             "new garden.")
    return OK
