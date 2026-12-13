"""`garden log types`: every kind of log entry, grouped, with what each asks for and where it's stored (#154)."""
import json
import textwrap

from . import journal
from .cli import OK
from .log_entry import _asks_for

TARGET, NAME, HELP = "log", "types", "every kind of entry, and what each asks for"


def add_arguments(p):
    p.add_argument("--json", action="store_true", help="as JSON: each type's details, and the tables it fills")


def run(a, out):
    if a.json:
        print(json.dumps({name: {"help": kind.help, "group": kind.group, "tables": ["journal"] + kind.tables(),
                                 "needs_one_of": list(kind.needs_one_of),
                                 "details": [{"name": d.name, "ask": d.ask, "required": d.required, "table": d.table,
                                              "kind": d.kind, "choices": list(d.choices or [])} for d in kind.details]}
                          for name, kind in journal.ENTRY_TYPES.items()}, indent=2))
        return OK
    for group, title in journal.GROUPS.items():
        out.info("%s:" % (title[0].upper() + title[1:]))
        for kind in journal.ENTRY_TYPES.values():
            if kind.group == group:
                out.info("  %-11s %s" % (kind.name, kind.help))
                for line in textwrap.wrap(_asks_for(kind), 100):
                    out.info("  %-11s %s" % ("", line))
    return OK
