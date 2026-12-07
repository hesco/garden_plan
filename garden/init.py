"""`garden init [DIR]`: create a garden.

Asks for the plan year, your site (postal code, zone, latitude, frost dates), what and how you grow, units, currency
and market region; every question has a default, and each has a flag. For a US postal code the zone, latitude and
frost dates are looked up (offline, garden/site.py) and offered as the defaults. DIR defaults to the folder recommended for
this computer (`garden config paths`). It copies the shipped reference data (keeping files already there), writes
garden.toml, builds the database with Settings for your plan year and no plantings, writes the text, and remembers
the garden as your default (--no-default to skip). --from-ods FILE then imports that workbook into the new garden.
--non-interactive (or --yes) takes the defaults and flags without asking."""
import argparse, datetime as dt, os, sys
from . import config, launcher, paths, site, workspace
from .db import GardenError
from .cli import OK, ask

TARGET, NAME, HELP = "init", None, "create a garden: settings, reference data, database (no plantings)"

# (dotted key, flag, prompt)
QUESTIONS = [
    ("plan.year", "--year", "Plan year"),
    ("site.postal_code", "--postal", "Postal code"),
    ("site.frost_probability", "--frost-probability", "Frost-date probability, % (50/30/10)"),
    ("site.zone", "--zone", "Hardiness zone"),
    ("site.latitude", "--latitude", "Latitude"),
    ("site.last_spring_frost", "--last-spring-frost", "Average last spring frost (MM-DD)"),
    ("site.first_fall_frost", "--first-fall-frost", "Average first fall frost (MM-DD)"),
    ("growing.medium", "--medium", "Growing in (containers/ground/both)"),
    ("growing.bag_sizes", "--bag-sizes", "Bag sizes you own, gallons"),
    ("growing.perennials", "--perennials", "Include perennials (yes/no)"),
    ("growing.start_from", "--start-from", "Start from (seed/starts/both)"),
    ("units.system", "--units", "Units (imperial/metric)"),
    ("units.currency", "--currency", "Currency"),
    ("market.region", "--market-region", "Market region (for farmers-market prices)"),
]


def add_arguments(p):
    p.add_argument("dir", metavar="DIR", nargs="?", help="where to create the garden (default: see garden config paths)")
    for key, flag, prompt in QUESTIONS:
        p.add_argument(flag, dest=key.replace(".", "__"), metavar="VALUE", help=prompt)
    p.add_argument("--start-date", metavar="YYYY-MM-DD", help="plan start (NOW anchor); default today, within the season")
    p.add_argument("--non-interactive", action="store_true", help="take defaults and flags; ask nothing (also --yes)")
    p.add_argument("--no-default", action="store_true", help="do not make this your default garden")
    p.add_argument("--from-ods", metavar="FILE", help="then import this garden_plan workbook into the new garden")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--link", action="store_true", help="create or repair the `garden` command link without asking")
    g.add_argument("--no-link", action="store_true", help="leave the `garden` command link alone")


def _fmt(v):
    return ",".join(str(x) for x in v) if isinstance(v, list) else ("yes" if v is True else "no" if v is False else v)


def answers(a, out):
    """{key: value} from flags, else prompts (interactive), else defaults. Values are validated."""
    interactive = not (a.non_interactive or a.yes) and sys.stdin.isatty()
    got, looked_up = {}, {}
    for key, flag, prompt in QUESTIONS:
        flagged = getattr(a, key.replace(".", "__"))
        default = workspace.default_year() if key == "plan.year" else looked_up.get(key, config.KEYS[key][1])
        if key == "site.frost_probability" and interactive and flagged is None:
            out.info("  " + site.PROBABILITY_NOTE % config.KEYS[key][1])
        if key == "site.zone":
            looked_up = _lookup(got, out)
            default = looked_up.get(key, default)
            if looked_up:
                got["site.source"] = looked_up["site.source"]
        if flagged is not None:
            got[key] = config.convert(key, flagged)
            continue
        if not interactive:
            if default not in (None, ""):
                got[key] = default
            continue
        while True:
            v = ask(a, "  " + prompt, _fmt(default) if default not in (None, "") else "")
            if v in (None, ""):
                break
            try:
                got[key] = config.convert(key, v)
                break
            except GardenError as e:
                out.info("    " + str(e))
    changed = [k for k, v in looked_up.items() if k != "site.source" and got.get(k) != v]
    if changed:
        got["site.source"] += "; changed by you: " + ", ".join(k.split(".", 1)[1] for k in changed)
    return got


def _lookup(got, out):
    """Zone, latitude and frost dates for the postal code answered so far (US only): {config key: value}."""
    postal = got.get("site.postal_code")
    if not postal or (got.get("site.country") or "US").upper() != "US":
        if not postal:
            out.info("  (No postal code: zone, latitude and frost dates default to Fairburn, GA, zone 8b.)")
        return {}
    if not site.available():
        out.info("  (" + site.missing_note() + ")")
        return {}
    r = site.lookup(postal, got.get("site.frost_probability", config.KEYS["site.frost_probability"][1]))
    if not r:
        out.info("  (%s is not in the postal-code tables; zone, latitude and frost dates keep their defaults.)" % postal)
        return {}
    out.info("  Postal code %s: %s." % (r["zip"], site.describe(r, metric=got.get("units.system") == "metric")))
    return site.config_values(r)


def check_link(args, out, fix=None, info=None):
    """Report the `garden` command (#36) and repair its link.

    fix=True repairs without asking, fix=False only reports, fix=None asks when someone is at the terminal.
    Shared by `garden init` and `garden doctor --fix-link`. Returns the survey (data), after any repair."""
    info = info or launcher.survey()
    for level, text, how_to_fix in launcher.findings(info):
        out.info("  command       %s%s" % ("" if level == "ok" else "WARN ", text))
        if how_to_fix and not (fix and how_to_fix.startswith("garden doctor --fix-link")):
            out.info("                -> " + how_to_fix)

    link, command, state = info["link"], info["command"], info["state"]
    if state in ("ok", "windows", "not-a-link", "packaged") or fix is False:
        return info

    if fix is None:
        interactive = not (getattr(args, "non_interactive", False) or args.yes) and sys.stdin.isatty()
        if not interactive:
            return info
        answer = ask(args, "  Point %s at %s? (yes/no)" % (link, command), "yes")
        if answer.strip().lower() not in ("y", "yes"):
            return info

    if getattr(args, "dry_run", False):
        out.info("                would link %s -> %s" % (link, command))
        return info

    try:
        launcher.fix(link, command)
    except GardenError as error:
        out.info("                " + str(error))
        return info

    out.info("                linked %s -> %s" % (link, command))
    if not launcher.on_path(os.path.dirname(link)):
        out.info("                %s is not on your PATH; add it (e.g. in ~/.profile) or open a new login shell"
                 % os.path.dirname(link))
    out.info("                if this shell still runs an old path: hash -r")
    return launcher.survey(command)


def run(a, out):
    target = a.dir or paths.recommend()["workspace"][0]
    target = os.path.abspath(os.path.expanduser(target))
    if os.path.exists(os.path.join(target, paths.CONFIG_NAME)):
        raise GardenError("%s is already a garden; `garden config show` shows its settings" % target)
    start = None
    if a.start_date:
        try:
            start = dt.date.fromisoformat(a.start_date)
        except ValueError:
            raise GardenError("--start-date must be YYYY-MM-DD")
    out.info("Creating a garden in %s" % target)
    got = answers(a, out)
    if a.dry_run:
        out.info("Dry run: would create %s with:" % os.path.join(target, paths.CONFIG_NAME))
        for k, v in got.items():
            out.info("  %s = %s" % (k, _fmt(v)))
        return OK
    s = workspace.create(target, got, set_default=not a.no_default, start=start)
    out.info("  garden.toml   %s" % s["garden_toml"])
    out.info("  data          %s (%d shipped file(s) copied%s)" % (s["data"], s["copied"],
             ", %d already there and kept" % len(s["kept"]) if s["kept"] else ""))
    out.info("  database      %s" % s["database"])
    out.info("  plan year     %d; start %s; %s" % (s["year"], s["start"], ", ".join("%s %s" % x for x in s["anchors"])))
    if s["default_file"]:
        out.info("  default       remembered in %s" % s["default_file"])
    if a.from_ods:
        from . import data_import_ods, data_dump
        out.info("Importing %s ..." % a.from_ods)
        ns = argparse.Namespace(data_dir=s["data"], file=a.from_ods, dry_run=False, yes=True, verbose=a.verbose,
                                quiet=a.quiet, no_color=a.no_color)
        code = data_import_ods.run(ns, out)
        if code != OK:
            return code
        ns.check = False
        data_dump.run(ns, out)
    if not a.no_link:
        check_link(a, out, fix=True if a.link else None)
    out.info("Next: cd %s, then `garden doctor`, `garden plant templates`, `garden plant enable VARIETY`, "
             "`garden sheet build`." % target)
    return OK
