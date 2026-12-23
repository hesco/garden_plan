"""`garden` command line: the parser, global switches, output and exit codes. See docs/app/Usage.md.

One module per command, named after its path: `garden data dump` is garden/data_dump.py, `garden doctor` is
garden/doctor.py. Each command module defines TARGET, NAME (None for a target without subcommands), HELP, optional
DEFAULTS, add_arguments(p) and run(a, out). Exit codes: 0 ok, 1 error, 2 usage, 3 nothing to do, 4 problems found."""
import argparse, importlib, os, re, sys
from . import schema, db
from .db import GardenError

OK, ERROR, USAGE, NOTHING, PROBLEMS = 0, 1, 2, 3, 4

# target -> (help, [command modules]); a target whose only module has NAME None takes no subcommand
TARGETS = {
    "data":   ("the database and its text form",
               ["data_dump", "data_load", "data_migrate", "data_check", "data_calculate", "data_import_ods",
                "data_schema", "data_sql", "data_export_shared", "data_import_shared", "data_codes"]),
    "sheet":  ("the workbook you plan in",
               ["sheet_template", "sheet_build", "sheet_pull", "sheet_status", "sheet_open"]),
    "plant":  ("decide what is in the plan",
               ["plant_enable", "plant_disable", "plant_cleanup", "plant_list", "plant_templates", "plant_status",
                "plant_gaps", "plant_bags", "plant_window"]),
    "crops":  ("the varieties table: values and where they come from",
               ["crops_list", "crops_show", "crops_set", "crops_alias"]),
    "init":   ("create a garden: settings, reference data, database (no plantings)", ["init"]),
    "config": ("this garden's settings (garden.toml) and where things live", ["config_show", "config_get", "config_set",
                                                                             "config_zone", "config_paths"]),
    "seed":   ("seeds: vendor pages into varieties, vendors and dated prices",
               ["seed_fetch", "seed_apply", "seed_add", "seed_fill", "seed_rename"]),
    "site":   ("postal code -> zone, latitude, frost dates (offline tables)", ["site_lookup", "site_build"]),
    "cal":    ("the plan's planting actions as a calendar file (.ics)", ["cal"]),
    "shop":   ("what to buy for the plan: bags, soil, seed, plants", ["shop"]),
    "images": ("photos and charts of the varieties you grow", ["images_search", "images_add", "images_fetch", "images_charts"]),
    "report": ("the PDF report, and reports from the garden log", ["report_build", "report_log"]),
    "save":   ("dump the text, commit the shared data, version or archive your plan", ["save"]),
    "doctor": ("check this installation: Python environment, LibreOffice, report tools, database, data", ["doctor"]),
    "docs":   ("read the documentation; rebuild the Usage pages from this --help and their templates",
               ["docs_read", "docs_rebuild"]),
    "gardens": ("your gardens: make one, list them, open one in this shell, which is in use",
                ["gardens_list", "gardens_init", "gardens_open", "gardens_close", "gardens_which", "gardens_add",
                 "gardens_rename", "gardens_forget", "gardens_shell_init", "gardens_sample"]),
    "history": ("the snapshots of your plan: list them, save one now, bring one back",
                ["history_list", "history_restore", "history_save"]),
    "find":   ("varieties and plantings by a few letters of their name, with short codes", ["find"]),
    "log":    ("the garden log: what you did, measured and harvested, as you do it (append-only)",
               ["log_list", "log_show", "log_totals", "log_spending", "log_types", "log_entry", "log_retract",
                "log_export", "log_import"]),
    "dev":    ("for working on garden, from a git checkout: try a pull request (gh-auth: with your gh sign-in), fill in its test recipe, keep the roadmap",
               ["dev_try", "dev_gh_auth", "dev_recipe", "dev_roadmap"]),
    "upgrade": ("a newer version of garden: check for one, back up, download and install it", ["upgrade_check", "upgrade_backup", "upgrade_backups", "upgrade_download", "upgrade_install", "upgrade_refresh_shared"]),
}
PLANNED = []


# The Okabe-Ito palette (Okabe & Ito, "Color Universal Design", 2002), the colour-blind-safe set colour-vision
# research recommends: its colours stay apart for red-blind, green-blind and blue-blind eyes and differ in brightness
# too. Blue for success and orange for warnings follow the accessibility advice to avoid the red-green axis; failures
# are vermillion, bold. Colour is never the only cue: the lines also say ok, WARN, FAIL (the maintainer, 2026-12-08).
# 24-bit where the terminal says it can (COLORTERM=truecolor, as Konsole does), else the nearest of the 256 colours.
OKABE_ITO = {                    # style: (R, G, B, nearest 256-colour index, bold)
    "ok": (86, 180, 233, 74, False),         # sky blue
    "warn": (230, 159, 0, 214, False),       # orange
    "fail": (213, 94, 0, 166, True),         # vermillion
}


def default_styles(environment):
    truecolour = environment.get("COLORTERM", "").lower() in ("truecolor", "24bit")
    codes = {}
    for name, (red, green, blue, index, bold) in OKABE_ITO.items():
        colour = "38;2;%d;%d;%d" % (red, green, blue) if truecolour else "38;5;%d" % index
        codes[name] = ("1;" if bold else "") + colour
    return codes


RESET = "\033[0m"
LINE_STYLES = (                  # (how a line starts, after its indent; style), first match wins
    (re.compile(r"(FAIL|ERROR|not ok\b|Refusing|Import refused)"), "fail"),
    (re.compile(r"(WARN|WARNING|NOTE\b|!\s)"), "warn"),
    (re.compile(r"(ok\b|OK\b|PASS)"), "ok"),
)
SGR_CODES = re.compile(r"^\d{1,3}(;\d{1,3})*$")


def styles(environment=None):
    """{style: escape sequence}: the defaults, with any valid GARDEN_COLORS entries in their place, e.g.
    GARDEN_COLORS="fail=1;7:ok=38;2;0;114;178" (SGR codes, as in GREP_COLORS: 1 bold, 7 reverse, 38;2;R;G;B a color). A malformed
    entry is ignored rather than refused, so a typo never stops a command (rule 9). The earlier spelling,
    GARDEN_COLOURS, is still read when GARDEN_COLORS is not set (#165)."""
    environment = os.environ if environment is None else environment
    codes = default_styles(environment)
    chosen = environment.get("GARDEN_COLORS", environment.get("GARDEN_COLOURS", ""))
    for entry in chosen.split(":"):
        name, _, value = entry.partition("=")
        if name.strip() in codes and SGR_CODES.match(value.strip()):
            codes[name.strip()] = value.strip()
    return {name: "\033[%sm" % code for name, code in codes.items()}


def wants_colour(stream, no_color=False, environment=None):
    """Colour only on a terminal, and never with --no-color or NO_COLOR set (https://no-color.org)."""
    environment = os.environ if environment is None else environment
    if no_color or environment.get("NO_COLOR") or environment.get("TERM") == "dumb":
        return False
    return hasattr(stream, "isatty") and stream.isatty()


def line_style(text):
    """The style a line of output gets from how it starts: FAIL/ERROR fail, WARN warn, ok ok; else None."""
    stripped = text.lstrip()
    for pattern, style in LINE_STYLES:
        if pattern.match(stripped):
            return style
    return None


def paint(text, style, environment=None):
    return styles(environment)[style] + text + RESET if style else text


class Out:
    """Command output. On a terminal, lines starting FAIL or ERROR, and everything written with err(), get the fail
    style (bold vermillion), WARN the warn style (orange), ok the ok style (sky blue), from the Okabe-Ito palette;
    never with --no-color or NO_COLOR, nor into a pipe or file. GARDEN_COLORS changes the styles."""

    def __init__(self, a):
        self.level = 0 if a.quiet else (2 if a.verbose else 1)
        no_color = getattr(a, "no_color", False)
        self.color = wants_colour(sys.stdout, no_color)
        self.error_color = wants_colour(sys.stderr, no_color)

    def coloured(self, parts):
        text = " ".join(str(part) for part in parts)
        return paint(text, line_style(text)) if self.color else text

    def info(self, *m):
        if self.level >= 1:
            print(self.coloured(m))

    def detail(self, *m):
        if self.level >= 2:
            print(self.coloured(m))

    def raw(self, text):
        """Text written to stdout exactly as given, whatever the verbosity: output another program reads, such as
        a document a command produced (#145: helpers don't print)."""
        sys.stdout.write(text)

    def err(self, *m):
        """An error, on stderr. stdout is flushed first: into a pipe or file Python buffers stdout but not stderr,
        so without it an error (or confirm's "pass --yes") lands ahead of the lines that led to it."""
        sys.stdout.flush()
        text = " ".join(str(part) for part in m)
        print(paint(text, "fail") if self.error_color else text, file=sys.stderr)


# ---------------------------------------------------------------- helpers shared by command modules
def confirm(a, out, what):
    """True if the user agreed (or passed --yes). Non-interactive runs need --yes."""
    if a.yes:
        return True
    if not sys.stdin.isatty():
        out.err("%s: pass --yes to apply (or --dry-run to preview)." % what)
        return False
    question = "%s? [y/N] " % what
    if sys.stdout.isatty():
        ans = input(question)
    else:
        # stdout is captured (`eval "$(garden ...)"`): the question goes to the terminal, not into the capture
        sys.stderr.write(question)
        sys.stderr.flush()
        ans = sys.stdin.readline()
    return ans.strip().lower() in ("y", "yes")


def ask(a, prompt, default, conv=str):
    """Prompt with a default when interactive and not --yes; otherwise the default."""
    if a.yes or not sys.stdin.isatty():
        return default
    while True:
        shown_default = "" if default in (None, "") else " [%s]" % default     # no empty [] when there's no default
        try:
            ans = input("%s%s: " % (prompt, shown_default)).strip()
        except EOFError:                # input ran out (Ctrl-D): the same as pressing Enter
            print()
            return default
        if not ans:
            return default
        try:
            return conv(ans)
        except ValueError:
            print("  not understood: %r" % ans)


def check_link(a, out, fix=None, info=None):
    """Report the `garden` command (#36) and repair its link: the terminal side of launcher.survey/findings/repair,
    shared by `garden init` and `garden doctor --fix-link`.

    fix=True repairs without asking, fix=False only reports, fix=None asks when someone is at the terminal.
    Returns the survey after any repair."""
    from . import launcher
    info = info or launcher.survey()
    for level, text, how_to_fix in launcher.findings(info):
        out.info("  command       %s%s" % ("" if level == "ok" else "WARN ", text))
        if how_to_fix and not (fix and how_to_fix.startswith("garden doctor --fix-link")):
            out.info("                -> " + how_to_fix)

    if not launcher.needs_repair(info) or fix is False:
        return info
    if fix is None:
        someone_is_there = not (getattr(a, "non_interactive", False) or a.yes) and sys.stdin.isatty()
        if not someone_is_there:
            return info
        answer = ask(a, "  Link %s? (yes/no)" % ", ".join("%s -> %s" % pair for pair in launcher.links_to_make(info)),
                     "yes")
        if answer.strip().lower() not in ("y", "yes"):
            return info

    result = launcher.repair(info, dry_run=getattr(a, "dry_run", False))
    links = result.get("links") or [(result["link"], result["command"])]
    if result["action"] == "would link":
        for link, command in links:
            out.info("                would link %s -> %s" % (link, command))
    elif result["action"] == "failed":
        out.info("                " + result["error"])
    elif result["action"] == "linked":
        for link, command in links:
            out.info("                linked %s -> %s" % (link, command))
        if not result["link_folder_on_path"]:
            out.info("                %s is not on your PATH; add it (e.g. in ~/.profile) or open a new login shell"
                     % os.path.dirname(result["link"]))
        out.info("                if this shell still runs an old path: hash -r")
    return result["survey"]


def counts_table(counts, out, before=None):
    for t in schema.TABLES:
        extra = "" if before is None else "   (now %d)" % before.get(t, 0)
        out.info("  %-20s %6d%s" % (t, counts.get(t, 0), extra))


def sheet_path(a, root, con=None):
    """The workbook a sheet command works on: -o/--output, FILE, or DATA/local/out/garden_plan_YEAR.ods."""
    from . import sheet
    return os.path.abspath(a.output or getattr(a, "file", None)
                           or sheet.default_out(root, con or db.connect(root, readonly=True)))


def print_changes(changes, out):
    """Print sheet.diff_sheet() results; returns the number of pullable changes."""
    from . import textio as T
    n = 0
    for kind, t, key, c, old, new in changes:
        if kind == "change":
            n += 1
            k = "|".join(T.fmt(x) for x in key) if isinstance(key, tuple) else T.fmt(key)
            out.info("  %-13s %s  %s: %r -> %r" % (t, k, c, old, new))
    for kind, t, key, c, old, new in changes:
        if kind == "info":
            out.info("  NOTE %-8s %s%s" % (t, (T.fmt(key) + ": ") if key is not None else "", new))
    return n


# ---------------------------------------------------------------- parser
def _global_opts(p, top):
    d = None if top else argparse.SUPPRESS
    p.add_argument("--data-dir", metavar="DIR", default=d,
                   help="data folder (default: $GARDEN_HOME, the nearest garden.toml, the garden open in this shell, or your default garden)")
    p.add_argument("--dry-run", action="store_true", default=False if top else d, help="show what would change; write nothing")
    p.add_argument("-y", "--yes", action="store_true", default=False if top else d, help="apply without prompting")
    p.add_argument("-v", "--verbose", action="store_true", default=False if top else d)
    p.add_argument("-q", "--quiet", action="store_true", default=False if top else d)
    p.add_argument("--no-color", action="store_true", default=False if top else d,
                   help="plain output, no color (as NO_COLOR does)")


class GardenParser(argparse.ArgumentParser):
    """argparse's parser, with the version at the end of every --help (#226), so you know which garden's help you
    are reading. Subcommands' parsers are this class too (add_subparsers makes its parsers of the parent's class).
    `garden docs rebuild` turns it off (docs.help_text): the Usage pages carry no version (#187), since one that
    changed with every commit made every two pull requests that rebuilt the pages conflict on all of them."""
    SHOW_VERSION = True

    def format_help(self):
        text = super().format_help()
        if not GardenParser.SHOW_VERSION:
            return text
        from .version import describe
        return text.rstrip("\n") + "\n\ngarden %s (garden --version)\n" % describe()


def _command(sub, common, mod):
    p = sub.add_parser(mod.NAME, parents=[common], help=mod.HELP, description=mod.__doc__,
                       aliases=getattr(mod, "ALIASES", []),                  # e.g. `garden docs app` (#193)
                       formatter_class=getattr(mod, "FORMATTER", argparse.HelpFormatter))   # FORMATTER: keep layout
    mod.add_arguments(p)
    p.set_defaults(func=mod.run, **getattr(mod, "DEFAULTS", {}))


def command_modules(module_names):
    """The command modules of a target, in order. A module may stand for several subcommands made from data (its
    SUBCOMMANDS list, e.g. one `garden log TYPE` per entry type, #154): each item has what a module has (NAME,
    HELP, __doc__, add_arguments, run)."""
    found = []
    for module_name in module_names:
        module = importlib.import_module("." + module_name, __package__)
        found.extend(getattr(module, "SUBCOMMANDS", None) or [module])
    return found


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    _global_opts(common, top=False)
    p = GardenParser(prog="garden", description="Plan a container garden of grow bags. See docs/app/Usage.md, and docs/app/Usage.garden.TARGET.md for each target.")
    from .version import describe
    p.add_argument("--version", action="version", version="garden " + describe())
    _global_opts(p, top=True)
    tg = p.add_subparsers(dest="target", metavar="TARGET")
    tg.required = True
    for target, (help_, modules) in TARGETS.items():
        mods = command_modules(modules)
        if len(mods) == 1 and mods[0].NAME is None:          # e.g. `garden doctor`
            t = tg.add_parser(target, parents=[common], help=help_, description=mods[0].__doc__)
            mods[0].add_arguments(t)
            t.set_defaults(func=mods[0].run, **getattr(mods[0], "DEFAULTS", {}))
            continue
        t = tg.add_parser(target, parents=[common], help=help_)
        default = next((m for m in mods if getattr(m, "DEFAULT", False)), None)
        sub = t.add_subparsers(dest="sub", metavar="SUBCOMMAND")
        sub.required = default is None
        if default:                                      # `garden docs` alone runs `garden docs read` (#193)
            default.add_arguments(t)
            t.set_defaults(func=default.run, sub=None, **getattr(default, "DEFAULTS", {}))
        for m in mods:
            _command(sub, common, m)
    for t in PLANNED:
        x = tg.add_parser(t, parents=[common], help="(planned)", add_help=True)
        x.add_argument("rest", nargs=argparse.REMAINDER)
        x.set_defaults(func=lambda a, out: (out.err("garden %s: planned, not built yet (see docs/app/Usage.md)." % a.target), ERROR)[1])
    return p


# Commands that keep their own history, or never change a plan
NO_SNAPSHOT_TARGETS = {"history", "dev", "docs", "doctor", "gardens", "upgrade"}


def history_before(a):
    """(the garden's folder, its database fingerprint) before a command, so a snapshot follows any change (#295).
    (None, None) when there is no garden here yet or the command never changes one."""
    if a.target in NO_SNAPSHOT_TARGETS or getattr(a, "dry_run", False):
        return None, None
    from . import history
    try:
        root = db.data_dir(getattr(a, "data_dir", None))
    except GardenError:
        return None, None
    try:
        history.ensure_baseline(root)
        history.save_if_due(root)
    except Exception:
        pass
    return root, history.database_fingerprint(root)


def history_after(a, out, root, before, code):
    """The snapshot, when the command succeeded and wrote to the database. A failure here is a note, never an error:
    the change itself is made (rule 9)."""
    if root is None or code != OK:
        return
    from . import history
    import shlex
    words = getattr(a, "command_words", sys.argv[1:])
    command_line = "garden " + " ".join(shlex.quote(word) for word in words)
    try:
        history.after_command(root, before, command_line, out)
    except Exception as problem:
        out.info("Note: the change is made, but its snapshot in the plan's history failed: %s" % problem)


def page_word_to_subcommand(words):
    """`garden docs PAGE` as `garden docs read PAGE` (#288): after a target whose default subcommand TAKES_A_PAGE, a
    word that names no subcommand is the page, not an error. Other words are left as they are."""
    target_at = next((index for index, word in enumerate(words) if word in TARGETS), None)
    if target_at is None:
        return words

    modules = command_modules(TARGETS[words[target_at]][1])
    default = next((module for module in modules if getattr(module, "DEFAULT", False)), None)
    if default is None or not getattr(default, "TAKES_A_PAGE", False):
        return words

    names = set()
    for module in modules:
        names.add(module.NAME)
        names.update(getattr(module, "ALIASES", []))
    following = next((index for index in range(target_at + 1, len(words)) if not words[index].startswith("-")), None)
    if following is None or words[following] in names:
        return words
    return words[:following] + [default.NAME] + words[following:]


def main(argv=None):
    p = build_parser()
    words = page_word_to_subcommand(list(argv) if argv is not None else sys.argv[1:])
    try:
        a = p.parse_args(words)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else USAGE
    out = Out(a)
    a.command_words = list(argv) if argv is not None else sys.argv[1:]
    try:
        return _run(a, out)
    finally:
        db.close_all()


def _run(a, out):
    try:
        root, before = history_before(a)
        code = a.func(a, out)
        history_after(a, out, root, before, code)
        return code
    except GardenError as e:
        out.err("garden: " + str(e))
        return ERROR
    except KeyboardInterrupt:
        out.err("interrupted")
        return ERROR
    except BrokenPipeError:            # e.g. `garden plant list | head`
        try:
            sys.stdout = open(os.devnull, "w")
        except OSError:
            pass
        return OK
