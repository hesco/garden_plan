"""`garden init [DIR]`: create a garden.

Asks for the plan year, your site (postal code, zone, latitude, frost dates), what and how you grow, units, currency
and market region; every question has a default, and each has a flag. For a US postal code the zone, latitude and
frost dates are looked up (offline, garden/site.py) and offered as the defaults. DIR defaults to the folder recommended for
this computer (`garden config paths`). It copies the shipped reference data (keeping files already there), writes
garden.toml, builds the database with Settings for your plan year and no plantings, writes the text, and remembers
the garden as your default (--no-default to skip). --from-ods FILE then imports that workbook into the new garden.
--non-interactive (or --yes) takes the defaults and flags without asking."""
import argparse, dataclasses, datetime as dt, os, sys
from . import config, paths, site, workspace
from .db import GardenError
from .cli import OK, ask, check_link

TARGET, NAME, HELP = "init", None, "create a garden: settings, reference data, database (no plantings)"

@dataclasses.dataclass
class Question:
    """One question `garden init` asks; a GUI can draw its own form from the same list."""
    key: str                    # dotted garden.toml key (config.KEYS)
    flag: str                   # the command-line flag that answers it
    label: str
    looked_up: bool = False     # the postal-code lookup suggests its default

    @property
    def choices(self):
        """The allowed answers, or None when any valid value will do."""
        return getattr(config.KEYS[self.key][0], "choices", None)

    @property
    def help(self):
        return config.KEYS[self.key][2]


QUESTIONS = [
    Question("plan.year", "--year", "Plan year"),
    Question("site.postal_code", "--postal", "Postal code"),
    Question("site.frost_probability", "--frost-probability", "Frost-date probability, % (50/30/10)"),
    Question("site.zone", "--zone", "Hardiness zone", looked_up=True),
    Question("site.latitude", "--latitude", "Latitude", looked_up=True),
    Question("site.last_spring_frost", "--last-spring-frost", "Average last spring frost (MM-DD)", looked_up=True),
    Question("site.first_fall_frost", "--first-fall-frost", "Average first fall frost (MM-DD)", looked_up=True),
    Question("growing.medium", "--medium", "Growing in (containers/ground/both)"),
    Question("growing.bag_sizes", "--bag-sizes", "Bag sizes you own, gallons"),
    Question("growing.bags_owned", "--bags-owned", "How many of each you own, gallons:count (e.g. 5:12, 7:4)"),
    Question("growing.need_lb_per_week", "--need-lb-per-week",
             "Food your household needs each week, lb (0 if you are not feeding anyone from it)"),
    Question("growing.perennials", "--perennials", "Include perennials (yes/no)"),
    Question("growing.winter", "--winter", "Keep gardening through the cold months (yes/no)"),
    Question("growing.start_from", "--start-from", "Start from (seed/starts/both)"),
    Question("units.system", "--units", "Units (imperial/metric)"),
    Question("units.currency", "--currency", "Currency"),
    Question("market.region", "--market-region", "Market region (for farmers-market prices)"),
    Question("history.snapshot", "--history",
             "Keep your plan's history when garden closes or you ask (on-close), or also every few changes or "
             "minutes (periodic)"),
]


def argparse_safe(label):
    """The question's label as argparse help text. argparse formats help with %, so a plain % in a label (the
    frost-probability question's) must be doubled, or `garden init --help` crashes."""
    return label.replace("%", "%%")


def add_arguments(p):
    p.add_argument("dir", metavar="NAME|DIR", nargs="?",
                   help="a name (backyard, \"Mom's yard\"): the garden goes in your gardens folder "
                        "(garden config paths gardens), named for it; or a folder (./here, ~/elsewhere)")
    p.add_argument("--name", help="the garden's name as you'd write it, when DIR is a folder (default: the folder's)")
    for question in QUESTIONS:
        p.add_argument(question.flag, dest=flag_dest(question.key), metavar="VALUE", help=argparse_safe(question.label))
    p.add_argument("--start-date", metavar="YYYY-MM-DD", help="plan start (NOW anchor); default today, within the season")
    p.add_argument("--non-interactive", action="store_true", help="take defaults and flags; ask nothing (also --yes)")
    p.add_argument("--no-default", action="store_true", help="do not make this your default garden")
    p.add_argument("--from-ods", metavar="FILE", help="then import this garden_plan workbook into the new garden")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--link", action="store_true", help="create or repair the `garden` command link without asking")
    g.add_argument("--no-link", action="store_true", help="leave the `garden` command link alone")


def flag_dest(key):
    return key.replace(".", "__")


def _fmt(v):
    return ",".join(str(x) for x in v) if isinstance(v, list) else ("yes" if v is True else "no" if v is False else v)


# --------------------------------------------------------------------------------------- the questions as data
EXAMPLE_SITE_NOTE = ("No postal code: zone, latitude and frost dates are the example site's (Lawrence, KS, 66044: zone 6b, "
                     "latitude 39.0, last spring frost Apr 17, first fall frost Oct 22). Give yours for your own.")


def suggested_defaults(answers_so_far):
    """The default for every question, given the answers so far. A US postal code (with the frost probability)
    suggests the zone, latitude and frost dates from the offline tables.

    Returns {"values": {key: default}, "notes": [text to show the gardener], "source": where the site values came
    from, or None}. No prompts, no printing: `garden init` and a GUI form both call it."""
    values = {question.key: config.KEYS[question.key][1] for question in QUESTIONS}
    values["plan.year"] = workspace.default_year()
    site_values, notes = site_suggestion(answers_so_far)
    values.update({key: value for key, value in site_values.items() if key in values})
    return {"values": values, "notes": notes, "source": site_values.get("site.source")}


def site_suggestion(answers_so_far):
    """({config key: value} looked up for the postal code, [notes]); empty when there is nothing to look up."""
    postal = answers_so_far.get("site.postal_code")
    if not postal:
        return {}, [EXAMPLE_SITE_NOTE]
    if (answers_so_far.get("site.country") or "US").upper() != "US":
        return {}, []
    if not site.available():
        return {}, [site.missing_note()]
    probability = answers_so_far.get("site.frost_probability", config.KEYS["site.frost_probability"][1])
    found = site.lookup(postal, probability)
    if not found:
        return {}, ["%s is not in the postal-code tables; zone, latitude and frost dates keep their defaults." % postal]
    description = site.describe(found, metric=answers_so_far.get("units.system") == "metric")
    return site.config_values(found), ["Postal code %s: %s." % (found["zip"], description)]


def note_changed_site_values(answers, suggestion):
    """Say in site.source which looked-up values the gardener changed."""
    if not suggestion or not suggestion["source"]:
        return answers
    answers = dict(answers)
    answers["site.source"] = suggestion["source"]
    looked_up_keys = [question.key for question in QUESTIONS if question.looked_up]
    changed = [key for key in looked_up_keys if key in answers and answers[key] != suggestion["values"].get(key)]
    if changed:
        answers["site.source"] += "; changed by you: " + ", ".join(key.split(".", 1)[1] for key in changed)
    return answers


def complete_answers(given):
    """Every question answered without asking: the values given ({key: value}, as typed: flags, a form), validated,
    else the default suggested by the answers so far (a postal code's lookup among them). For --non-interactive and
    for a GUI's form. Returns (answers, notes to show the gardener); GardenError names a value that isn't valid."""
    got = {}
    suggestion = None
    for question in QUESTIONS:
        if question.looked_up and suggestion is None:
            suggestion = suggested_defaults(got)
        default = (suggestion or suggested_defaults(got))["values"][question.key]

        if given.get(question.key) is not None:
            got[question.key] = config.convert(question.key, given[question.key])
        elif default not in (None, ""):
            got[question.key] = default

    notes = suggestion["notes"] if suggestion else []
    return note_changed_site_values(got, suggestion), notes


# --------------------------------------------------------------------------------------- asking at the terminal
def ask_answers(a, out, given):
    """At the terminal: each question the flags didn't answer, with the default the answers so far suggest. An
    answer that isn't valid is asked again."""
    got = {}
    suggestion = None
    for question in QUESTIONS:
        if question.key == "site.frost_probability" and question.key not in given:
            out.info("  " + site.PROBABILITY_NOTE % config.KEYS[question.key][1])
        if question.looked_up and suggestion is None:
            suggestion = suggested_defaults(got)
            print_site_notes(suggestion["notes"], out)
        default = (suggestion or suggested_defaults(got))["values"][question.key]

        if question.key in given:
            got[question.key] = config.convert(question.key, given[question.key])
            continue

        while True:
            answer = ask(a, "  " + question.label, _fmt(default) if default not in (None, "") else "")
            if answer in (None, ""):
                break
            try:
                got[question.key] = config.convert(question.key, answer)
                break
            except GardenError as error:
                out.info("    " + str(error))
    return note_changed_site_values(got, suggestion)


def print_site_notes(notes, out):
    for note in notes:
        out.info("  (%s)" % note if not note.startswith("Postal code") else "  " + note)


def garden_target(argument, name=None, osname=None):
    """(folder, display name) for `garden init NAME|DIR` (#211): a bare name goes in the gardens folder, under its
    URL-safe form; a folder is used as given. With neither, the default name in the gardens folder."""
    if argument is None or paths.is_garden_name(argument):
        display = name or argument or paths.DEFAULT_GARDEN_NAME
        return os.path.join(paths.gardens_dir(osname), paths.garden_slug(display)), display
    folder = os.path.abspath(os.path.expanduser(argument))
    return folder, name or os.path.basename(folder.rstrip(os.sep))


def run(a, out):
    argument = a.dir
    if argument is None and not (a.non_interactive or a.yes):
        argument = ask(a, "Garden name (its folder goes in %s)" % paths.gardens_dir(), paths.DEFAULT_GARDEN_NAME)
    target, display_name = garden_target(argument, a.name)
    if os.path.exists(os.path.join(target, paths.CONFIG_NAME)):
        raise GardenError("%s is already a garden; `garden config show` shows its settings" % target)
    start = None
    if a.start_date:
        try:
            start = dt.date.fromisoformat(a.start_date)
        except ValueError:
            raise GardenError("--start-date must be YYYY-MM-DD")
    shown = "\"%s\"" % display_name if display_name != os.path.basename(target) else "a garden"
    out.info("Creating %s in %s" % (shown, target))
    given = {question.key: getattr(a, flag_dest(question.key)) for question in QUESTIONS
             if getattr(a, flag_dest(question.key)) is not None}
    if not (a.non_interactive or a.yes) and sys.stdin.isatty():
        got = ask_answers(a, out, given)
    else:
        got, notes = complete_answers(given)
        print_site_notes(notes, out)
    got["garden.name"] = display_name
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
    from . import gardens
    if len(gardens.all_gardens()) > 1 and not gardens.rc_has_line():
        out.info("You have more than one garden now. To open one by name in a shell (and see it in the prompt): "
                 '`eval "$(%s gardens shell-init --install)"` (asks before it adds a line to %s, and loads it '
                 "in this shell)." % (gardens.command_name(), gardens.rc_file()))
    return OK
