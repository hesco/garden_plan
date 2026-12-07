"""`garden config zone`: look up zone, latitude and frost dates from the postal code (US; offline tables, #8).

Shows what would change in garden.toml and asks before writing (--yes to skip, --dry-run to only show).
--postal CODE uses (and saves) another postal code; --probability 10|30|50 another frost-date probability.
Frost dates: 50 = the median date; 30 = the threshold the Old Farmer's Almanac uses (default); 10 = the most cautious.
New frost dates move the plan the way `config set` does: it lists the plantings that move and asks first."""
from . import config, site
from .db import GardenError
from .cli import OK, NOTHING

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


def run(args, out):
    from .config_set import change_site_settings

    config_path, config_data = config.locate(args.data_dir)
    lookup, differences = changes(config_data, args.postal, args.probability)

    metric = config.get(config_data, "units.system") == "metric"
    out.info("Postal code %s: %s." % (lookup["zip"], site.describe(lookup, metric=metric)))
    out.info(site.PROBABILITY_NOTE % lookup["probability"])
    if not differences:
        out.info("garden.toml already has these values.")
        return NOTHING

    new_values = {key: new_value for key, (_, new_value) in differences.items()}
    return change_site_settings(args, out, config_path, config_data, new_values)
