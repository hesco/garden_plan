"""Short codes for varieties and plantings (#229): type `s104` (or just `104`) where a command wants
"Claytonia / miner's lettuce" or 'kale|NOW26|0|transplant'.

**How codes are made** (the maintainer, 2026-12-12 15:31): a number, given once and kept with the variety or planting,
never given to anything else (Q1). Two spaces of 1-9999, each with a letter (Q3), written with four digits (Q5,
@hesco, 2026-12-12), so codes sort the same as text and as numbers; typed, the zeros are optional (s28 is s0028):

    s   system: what garden ships (the templates' varieties and plantings), the same in every garden;
        kept in crops/codes.csv, shipped with the rest of the reference data
    u   user: what you add (your own varieties, a planting of your own variety); kept in local/plan/codes.csv

A code names a variety or a planting; a command knows which it wants (Q4), so `s104` is read as a variety by
`garden plant enable` and as a planting by `garden plant status`. The full name (or planting id) works as before.

A variety or planting gets its user code the first time codes are shown or looked up (ensure()), numbered in name
order after the highest user code given so far; codes are never taken back, so a deleted variety's code stays its own.

`garden find TEXT` is the query (search()): three characters of a name give the matching varieties and plantings
with their codes, for the next command; a GUI's autocomplete or pull-down calls the same function (#25).
"""
import re

from .db import GardenError

SPACES = {"s": "system_codes", "u": "user_codes"}
KINDS = ("variety", "planting")
MAX_NUMBER = 9999
DIGITS = 4                  # codes are written with four digits, s0028, so they sort as text too (#229 Q5)
CODE_PATTERN = re.compile(r"^([su]?)0*(\d{1,4})$", re.IGNORECASE)     # typed: s28, S0028, 0028 or 28


def code_text(space, number):
    """The code as garden writes it, shows it and stores it beside a log entry: s0028, u0007."""
    return "%s%0*d" % (space, DIGITS, int(number))


def is_code(text):
    return bool(text) and bool(CODE_PATTERN.match(text.strip()))


def cleaned(text):
    """A typed code as garden writes it: "S28 " and "28" in the system space are s0028. Not a code: unchanged."""
    if not is_code(text):
        return text
    space, number = CODE_PATTERN.match(text.strip()).groups()
    return code_text(space.lower(), number) if space else text.strip()


# ---------------------------------------------------------------------------------------------- what has a code
def names_of(connection, kind):
    """Every variety (the varieties table and the templates' crops) or every planting id (templates and plan)."""
    if kind == "variety":
        queries = ["SELECT variety FROM varieties", "SELECT crop FROM planting_templates"]
    else:
        queries = ["SELECT planting_id FROM planting_templates", "SELECT planting_id FROM plantings"]
    found = set()
    for query in queries:
        found.update(row[0] for row in connection.execute(query) if row[0])
    return sorted(found)


def all_codes(connection, kind=None):
    """[{code, space, kind, number, name}], system codes first, then user codes, each by number."""
    found = []
    for space, table in SPACES.items():
        query = "SELECT kind, number, name FROM %s%s ORDER BY kind, number" % (table, " WHERE kind = ?" if kind else "")
        for row_kind, number, name in connection.execute(query, (kind,) if kind else ()):
            found.append({"code": code_text(space, number), "space": space, "kind": row_kind,
                          "number": int(number), "name": name})
    return found


def codes_by_name(connection, kind):
    """{name: its code}: the system code where there is one, else the user code."""
    found = {}
    for code in all_codes(connection, kind):        # system codes come first, so they win
        found.setdefault(code["name"], code["code"])
    return found


def ensure(connection, space="u"):
    """Give a code to every variety and planting that has none, in `space` ("u", or "s" for garden's own shipped
    data). Returns the codes given. A code is never given twice: numbering goes on after the highest given."""
    table = SPACES[space]
    given = []
    for kind in KINDS:
        have = codes_by_name(connection, kind)
        missing = [name for name in names_of(connection, kind) if name not in have]
        if not missing:
            continue
        highest = connection.execute("SELECT MAX(number) FROM %s WHERE kind = ?" % table, (kind,)).fetchone()[0] or 0
        for name in missing:
            highest = int(highest) + 1
            if highest > MAX_NUMBER:
                raise GardenError("no %s codes left for %ss (%d given): time to widen them (#229)"
                                  % (space, kind, MAX_NUMBER))
            connection.execute("INSERT INTO %s (kind, number, name) VALUES (?, ?, ?)" % table, (kind, highest, name))
            given.append({"code": code_text(space, highest), "kind": kind, "name": name})
    connection.commit()
    return given


def rename(connection, kind, old_name, new_name):
    """A renamed variety keeps its code (garden seed rename)."""
    for table in SPACES.values():
        connection.execute("UPDATE %s SET name = ? WHERE kind = ? AND name = ?" % table, (new_name, kind, old_name))


# ---------------------------------------------------------------------------------------------- reading a code
def resolve(connection, kind, text):
    """The name (or planting id) that `text` stands for: a code's, or `text` itself when it isn't a code.
    A bare number is the system code or the user code, whichever exists; when both do, garden asks which."""
    if not text or not is_code(text):
        return text
    space, number = CODE_PATTERN.match(text.strip()).groups()
    spaces = [space.lower()] if space else list(SPACES)
    matches = []
    for candidate in spaces:
        row = connection.execute("SELECT name FROM %s WHERE kind = ? AND number = ?" % SPACES[candidate],
                                 (kind, int(number))).fetchone()
        if row:
            matches.append((code_text(candidate, number), row[0]))
    if len(matches) == 1:
        return matches[0][1]
    if len(matches) > 1:
        raise GardenError("%s is two %s: %s. Say which, with its letter."
                          % (text, {"variety": "varieties", "planting": "plantings"}[kind], "; ".join("%s %s" % match for match in matches)))
    raise GardenError("no %s has the code %s. `garden find TEXT` shows codes by name (three letters will do)"
                      % (kind, text))


def resolve_argument(connection, kind, text, out=None):
    """resolve(), saying what a code stood for, so the next lines make sense."""
    name = resolve(connection, kind, text)
    if out is not None and name != text:
        out.info("%s is %s" % (cleaned(text), name))      # s28 is shown as s0028: how garden writes it
    return name


# ---------------------------------------------------------------------------------------------- the query
def words(text):
    """The words of a name or a search, for matching: any case, without quotes or punctuation."""
    return re.findall(r"[0-9a-z]+", (text or "").lower())


def matches(name, text):
    """Whether every word of `text` is in `name`, in any order and any case (@hesco, 2026-12-13: "should not have to
    remember whether henry was good or old to find the king"). A word may be the start of one: "sib" finds Siberian,
    and "king" finds King but not Bocking."""
    name_words = words(name)
    return all(any(name_word.startswith(word) for name_word in name_words) for word in words(text))


def search(connection, text, kind=None, limit=None):
    """[{code, kind, name, ...}]: the varieties and plantings whose name has every word of `text` (any case, any
    order: `matches`), or whose code it is. A planting also says its variety, bags and status in the plan; a variety, whether it's in the plan."""
    ensure(connection)
    wanted = (text or "").strip().lower()
    found = []
    for one_kind in (kind,) if kind else KINDS:
        codes = codes_by_name(connection, one_kind)
        resolved = None
        if wanted and is_code(wanted):
            try:
                resolved = resolve(connection, one_kind, wanted)
            except GardenError:
                resolved = None
        for name in names_of(connection, one_kind):
            details = _details(connection, one_kind, name)
            searched = name + " " + (details.get("variety") or "")       # a planting: by its variety too
            if wanted and not matches(searched, wanted) and name != resolved:
                continue
            found.append(dict({"code": codes.get(name), "kind": one_kind, "name": name}, **details))
    found.sort(key=lambda match: (KINDS.index(match["kind"]), match["name"].lower()))
    return found[:limit] if limit else found


def best_first(found, text):
    """The matches of search(), best first (#353): the code typed, then what's in the plan, then names that start
    with the first word typed, then the rest as search() ordered them."""
    wanted = (text or "").strip().lower()
    first_word = wanted.split()[0] if wanted.split() else ""

    def rank(match):
        is_the_code = bool(wanted) and cleaned(wanted) == (match.get("code") or "").lower()
        starts_so = bool(first_word) and match["name"].lower().startswith(first_word)
        return (not is_the_code, not match.get("in_plan"), not starts_so)

    return sorted(found, key=rank)


def _details(connection, kind, name):
    if kind == "variety":
        bags = connection.execute("SELECT SUM(bags_to_plant) FROM plantings WHERE species_variety = ? "
                                  "OR species_variety LIKE ?", (name, name + " — %")).fetchone()[0]
        return {"in_plan": bool(bags), "bags": bags or 0}
    row = connection.execute("SELECT species_variety, MAX(bags_to_plant), status FROM plantings WHERE planting_id = ?",
                             (name,)).fetchone()
    if row and row[0]:
        return {"variety": row[0], "bags": row[1] or 0, "status": row[2], "in_plan": bool(row[1])}
    template = connection.execute("SELECT species_variety FROM planting_templates WHERE planting_id = ?",
                                  (name,)).fetchone()
    return {"variety": template[0] if template else None, "bags": 0, "status": None, "in_plan": False}
