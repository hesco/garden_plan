"""`garden log TYPE`: one subcommand per kind of entry in the garden log (#154): `garden log harvest`,
`garden log water`, `garden log soil-temp`, ... (`garden log types` lists them all, with what each asks for).

The model (garden/journal.py) knows what each entry type needs; this is the controller: it takes the details from
the command line, asks for the ones an entry can't do without when someone is at the terminal, and records the entry.
Without a terminal (or with --yes), a missing detail is a warning and the entry is recorded anyway (rule 9): fill it
in later with a correction (`--supersedes ID`).

    garden log harvest 1.2 lb --variety "Kale 'Dwarf Siberian'"
    garden log plant-out --planting 'kaledwarfsiberian|LSF27|0|transplant' --date 2027-03-20
    garden log soil-temp 48 --depth 4 --space "15 gal bags"
    garden log note "start the kale two weeks earlier" --next-season

Entries are never changed or deleted (append-only, Q6): a correction is a new entry with --supersedes, and
`garden log retract ID` withdraws one. `garden save` writes the log's text to data/local/journal/.
"""
import argparse
import json
import textwrap

from . import codes, db, identity, journal
from .cli import OK, ask

TARGET = "log"          # its subcommands are SUBCOMMANDS, one per entry type (cli.command_modules)

# The details an entry type takes in order as plain words (`garden log harvest 1.2 lb`), before its options.
WORDS = {"harvest": ["quantity", "unit"], "use": ["quantity", "unit"], "seed-start": ["quantity", "unit"],
         "direct-sow": ["quantity", "unit"], "plant-out": ["quantity", "unit"], "thin": ["quantity", "unit"],
         "pot-up": ["quantity", "unit"], "water": ["quantity", "unit"], "feed": ["product", "quantity", "unit"],
         "amend": ["product", "quantity", "unit"], "mulch": ["product"], "cover": ["product"], "pest": ["product"],
         "purchase": ["item", "quantity", "unit"], "save-seed": ["quantity", "unit"], "germinate": ["up", "sown"],
         "soil-temp": ["soil_temp"], "air-temp": ["air_temp"], "rain": ["rain"], "sun": ["sun"], "note": ["note"],
         "fail": ["note"], "move": ["space"]}


class EntryCommand:
    """A `garden log TYPE` subcommand, made from its entry type (what cli expects of a command module)."""

    def __init__(self, kind):
        self.kind = kind
        self.NAME = kind.name
        self.HELP = kind.help
        self.__doc__ = textwrap.fill("`garden log %s`: %s. %s" % (kind.name, kind.help, _asks_for(kind)), 78)
        self.FORMATTER = argparse.RawDescriptionHelpFormatter

    def add_arguments(self, parser):
        words = WORDS.get(self.kind.name, [])
        if words:
            parser.add_argument("words", nargs="*", metavar=" ".join(word.upper() for word in words),
                                help="the same as %s, in that order" % ", ".join("--" + _option(w) for w in words))
        for detail in self.kind.details:
            if detail.kind == "flag":
                parser.add_argument("--" + _option(detail.name), action="store_true", dest=detail.name,
                                    help=_escaped(detail.ask))
            else:
                parser.add_argument("--" + _option(detail.name), dest=detail.name, metavar=_metavar(detail),
                                    choices=detail.choices, help=_escaped(detail.ask) + (" (needed)" if detail.required else ""))
        if not any(detail.name == "note" for detail in self.kind.details):
            parser.add_argument("--note", help="anything else worth remembering")
        parser.add_argument("--date", metavar="YYYY-MM-DD", help="when it happened (default: today)")
        parser.add_argument("--supersedes", metavar="ID", help="a correction: this entry replaces entry ID")
        parser.add_argument("--by", metavar="NAME", help="who did it (default: you: your full name, or login name)")
        parser.add_argument("--json", action="store_true", help="print the entry as JSON")

    def run(self, a, out):
        values = details_given(self.kind, vars(a), getattr(a, "words", None))
        ask_for_missing(self.kind, values, a)

        root = db.data_dir(a.data_dir)
        if a.dry_run:
            out.info("Would log %s: %s" % (self.kind.name, describe_values(values)))
            return OK
        connection = db.connect(root)
        try:
            for kind in ("variety", "planting"):              # a short code (#229) stands for the name
                values[kind] = codes.resolve_argument(connection, kind, values.get(kind), out)
            supersedes = journal.find(connection, a.supersedes)["id"] if a.supersedes else None
            entry = journal.record(connection, self.kind.name, values, happened_on=a.date,
                                   recorded_by=a.by or identity.default_name(), supersedes=supersedes)
        finally:
            connection.close()

        if a.json:
            print(json.dumps(entry, indent=2, default=str))
            return OK
        out.info("ok    logged %s, %s: %s   (id %s)" % (entry["entry_type"], entry["happened_on"],
                                                       describe_entry(entry), entry["id"][:8]))
        moved = entry.get("planting_moved")
        if moved:
            out.info("ok    planting %s: status %s%s" % (moved["planting"], moved["status"],
                     ", planted %s" % moved["planted_date_actual"] if moved["planted_date_actual"] else ""))
        for warning in entry["warnings"]:
            out.info("WARN  %s. To correct it: garden log %s ... --supersedes %s"
                     % (warning, entry["entry_type"], entry["id"][:8]))
        return OK


def _escaped(text):
    """argparse formats help with %: a literal one (organic matter, %) is written %%."""
    return text.replace("%", "%%")


def _option(name):
    return name.replace("_", "-")


def _metavar(detail):
    return {"number": "N", "date": "YYYY-MM-DD"}.get(detail.kind, detail.name.upper())


def _asks_for(kind):
    needed = [detail.name for detail in kind.details if detail.required]
    optional = [detail.name for detail in kind.details if not detail.required]
    parts = []
    if needed:
        parts.append("Needs: %s." % ", ".join(needed))
    if kind.needs_one_of:
        parts.append("Needs %s." % " or ".join(kind.needs_one_of))
    if optional:
        parts.append("Also takes: %s." % ", ".join(optional))
    tables = kind.tables()
    parts.append("Stored in: journal%s." % ("".join(", " + table for table in tables)))
    if kind.planting_status:
        parts.append("With --planting, also sets that planting's status to %s%s, as `garden plant status` does."
                     % (kind.planting_status, " and its planted date" if kind.planting_status != "harvesting" else ""))
    return " ".join(parts)


def details_given(kind, options, words=()):
    """{detail name: value} from the options given ({name: value}, as a form or the command line has them), then
    from the plain words for the details not given as options. Plain values in, so a GUI can call it too (#145)."""
    values = {detail.name: options.get(detail.name) for detail in kind.details}
    values["note"] = options.get("note")
    words = list(words or [])
    for name in WORDS.get(kind.name, []):
        if not words:
            break
        if values.get(name) in (None, ""):
            values[name] = words.pop(0)
    if words:
        extra = " ".join(words)
        values["note"] = "%s %s" % (values["note"], extra) if values.get("note") else extra
    return values


def ask_for_missing(kind, values, a):
    """When someone is at the terminal, ask for each detail this entry type can't do without (Q7: the controller
    prompts for exactly what the model says it needs). Otherwise leave them: record() warns."""
    for name, question in journal.missing_details(kind.name, values):
        if name in kind.needs_one_of and len(kind.needs_one_of) > 1:
            ask_which_reference(kind, values, a)
            continue
        answer = ask(a, "  %s?" % (question[0].upper() + question[1:]), None)
        if answer not in (None, ""):
            values[name] = answer


def ask_which_reference(kind, values, a):
    """An entry about "a planting or a variety" asks which kind first, then which one (#232).

    The answer lands in the planting or the variety column, so the entry says which table it refers to, and a short
    code is looked up among that kind only: s1 the variety is not s1 the planting."""
    reference_kind = ask(a, "  A %s? (%s)" % (" or a ".join(kind.needs_one_of), "/".join(kind.needs_one_of)),
                         None, conv=lambda answer: _one_of(answer, kind.needs_one_of))
    if reference_kind is None:
        return

    question = journal.REFERENCE_QUESTIONS[reference_kind]
    answer = ask(a, "  %s?" % (question[0].upper() + question[1:]), None)
    if answer not in (None, ""):
        values[reference_kind] = answer


def _one_of(answer, names):
    """The name `answer` stands for: the whole word or its first letters (p, var). ValueError asks again."""
    matches = [name for name in names if name.startswith(answer.strip().lower())]
    if len(matches) != 1:
        raise ValueError(answer)
    return matches[0]


def describe_values(values):
    return ", ".join("%s %s" % (name, value) for name, value in values.items() if value not in (None, "", False))


def _describe_related(table, row):
    """A related row in a few words: "soil_temp 48 F at 4 in", "24 sown, 18 up", "eaten", "$4.25 at Baker Creek"."""
    if table == "journal_readings":
        depth = " at %s in" % row["depth_in"] if row.get("depth_in") not in (None, "") else ""
        return "%s %s %s%s" % (row["measure"], row["reading"], row.get("unit") or "", depth)
    if table == "journal_counts":
        return "%s sown, %s up" % (row.get("sown"), row.get("up"))
    if table == "journal_uses":
        return row["disposition"] + (" for $%s" % row["price_usd"] if row.get("price_usd") not in (None, "") else "")
    if table == "journal_purchases":
        cost = " $%s" % row["cost_usd"] if row.get("cost_usd") not in (None, "") else ""
        vendor = " at %s" % row["vendor"] if row.get("vendor") else ""
        category = " (%s)" % row["category"] if row.get("category") else ""
        return "%s%s%s%s" % (row.get("item") or "", category, cost, vendor)
    if table == "journal_seed_lots":
        return "a seed lot of %s (%s)" % (row.get("variety"), row.get("origin"))
    return ", ".join("%s %s" % (column, value) for column, value in row.items()
                     if column != "journal_id" and value not in (None, ""))


def describe_entry(entry):
    """One line: what, of which, how much. A purchase leads with what was bought."""
    related = entry.get("related") or {}
    parts = [_describe_related("journal_purchases", row) for row in related.get("journal_purchases", [])]
    parts += [entry.get(column) for column in ("variety", "planting", "product", "space") if entry.get(column)]
    if entry.get("quantity") is not None:
        amount = "%s %s" % (entry["quantity"], entry.get("unit") or "")
        if entry.get("quantity_g") is not None and entry.get("unit") != "g":
            amount += " (%s g)" % entry["quantity_g"]
        parts.append(amount.strip())
    for table, rows in related.items():
        if table != "journal_purchases":
            parts.extend(_describe_related(table, row) for row in rows)
    if entry.get("note"):
        parts.append('"%s"' % entry["note"])
    if entry.get("next_season"):
        parts.append("(for next season)")
    return "; ".join(str(part) for part in parts) or "(no details)"


SUBCOMMANDS = [EntryCommand(kind) for kind in journal.ENTRY_TYPES.values()]
