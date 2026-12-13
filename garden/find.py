"""`garden find TEXT`: varieties and plantings whose name has every word of TEXT (any case, any order; each word
matching the start of one in the name), each with its short code
(#229), for the next command: `garden find hen` -> `s12  Hen of the woods ...` -> `garden plant enable s12`.

Three characters are usually enough; fewer works too, with a longer list. A code finds its own variety and planting
(`garden find s104`). --json gives the same list to a program: it's what a GUI's autocomplete or pull-down asks (#25).
With no TEXT, every variety and planting, with its code."""
import json

from . import codes, db
from .cli import NOTHING, OK

TARGET, NAME, HELP = "find", None, "varieties and plantings by a few letters of their name, with their short codes"


def add_arguments(p):
    p.add_argument("text", metavar="TEXT", nargs="*", default=[],
                   help="a few letters of any words of a name, in any order, no quotes needed (or a code)")
    p.add_argument("--varieties", action="store_const", const="variety", dest="kind", help="varieties only")
    p.add_argument("--plantings", action="store_const", const="planting", dest="kind", help="plantings only")
    p.add_argument("--in-plan", action="store_true", help="only what's in the plan (bags above 0)")
    p.add_argument("--json", action="store_true", help="as JSON")


def run(a, out):
    a.text = " ".join(a.text)              # garden find king good: the words, unquoted
    connection = db.connect(db.data_dir(a.data_dir))
    try:
        found = codes.search(connection, a.text, a.kind)
    finally:
        connection.close()
    if a.in_plan:
        found = [match for match in found if match["in_plan"]]

    if a.json:
        print(json.dumps(found, indent=2))
        return OK if found else NOTHING
    if not found:
        out.info("Nothing matches %r. Try fewer letters, or another part of the name." % a.text)
        return NOTHING
    if 0 < len(a.text.strip()) < 3:
        out.info("(%d %s for %r; three letters narrow it down)" % (len(found), "match" if len(found) == 1 else "matches", a.text))
    for kind, title in (("variety", "Varieties"), ("planting", "Plantings")):
        matches = [match for match in found if match["kind"] == kind]
        if not matches:
            continue
        out.info("%s:" % title)
        for match in matches:
            out.info("  %-6s %s" % (match["code"], describe(match)))
    next_step = "garden plant enable CODE" if any(m["kind"] == "variety" for m in found) else "garden plant status CODE"
    out.info("Use a code where a command wants the name: %s." % next_step)
    return OK


def describe(match):
    if match["kind"] == "variety":
        return match["name"] + ("   (in the plan: %g bags)" % match["bags"] if match["in_plan"] else "")
    plan = "%g bags, %s" % (match["bags"], match["status"] or "new") if match["in_plan"] else "not in the plan"
    return "%-32s %s   (%s)" % (match["name"], match.get("variety") or "", plan)
