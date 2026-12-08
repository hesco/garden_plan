"""`garden plant`: what is in the plan. Rows come from planting templates; nothing here needs LibreOffice.

A window is (anchor, start_method) within a crop's templates, e.g. FFF27 / direct. Its successions are numbered
1..N and spaced by the interval: offset_n = offset_1 + (n - 1) * interval. A succession is one row (direct sow,
lone transplant of bought starts, tubers, ...) or a start-indoors + transplant pair sharing one planting_id."""
import json, os, re
from collections import OrderedDict
from . import schema, textio
from .db import GardenError
from .imp_ods import crop_of

SEASON = {"NOW": "now / winter", "LSF": "spring", "FFF": "fall"}
KEEP_STATUSES = schema.VALID_STATUS
from . import paths
REF_JSON = paths.crop_reference(paths.shipped_data())     # default; callers pass the data folder's copy


def _rows(con, sql, *a):
    cur = con.execute(sql, a)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def slug(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]", " ", re.sub(r"\(.*?\)", "", (t or "").lower()))).strip()


def _sing(w):
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


# ------------------------------------------------------------------ which templates does a variety use?
def resolve(con, variety, ref_json=None):
    """(template crop, how) for a variety in the varieties table."""
    var = {r[0]: r[1] for r in con.execute("SELECT variety, date_confidence FROM varieties")}
    if variety not in var:
        close = [v for v in var if _norm(variety) and _norm(variety) in _norm(v)]
        raise GardenError("%r is not in varieties.%s" % (variety, (" Did you mean: " + "; ".join(close[:5])) if close else ""))
    crops = OrderedDict((r[0], 1) for r in con.execute("SELECT crop FROM planting_templates ORDER BY ord"))
    if variety in crops:
        return variety, "own templates"
    # 1. the generic row seed_ingest filled this variety from, recorded in date_confidence
    for m in re.finditer(r"from (?:workbook row )?'(.+?)'(?:\s|;|$|\))", var[variety] or ""):
        if m.group(1) in crops:
            return m.group(1), "templates of %r (the row its blanks were filled from)" % m.group(1)
    # 2. the alias map of crops/crop_reference.json (the data folder's, else the shipped one)
    words = _norm(variety.split("'")[0] if "'" in variety else variety).split()
    variants = [" ".join(words)] + [" ".join(words[i:i + 2]) for i in range(len(words) - 1)] + words
    variants += [_sing(w) for w in variants]
    try:
        aliases = json.load(open(ref_json or REF_JSON, encoding="utf-8")).get("aliases_to_rows", {})
    except (OSError, ValueError):
        aliases = {}
    for v in variants:
        if aliases.get(v) in crops:
            return aliases[v], "templates of %r (alias %r)" % (aliases[v], v)
    # 3. a generic crop with the same first word
    for v in variants:
        hits = [c for c in crops if _norm(c) and _sing(_norm(c).split()[0]) == _sing(v)]
        hits.sort(key=lambda c: "variety tbd" not in c.lower())
        if hits and len(v) > 2:
            return hits[0], "templates of %r (same crop name)" % hits[0]
    raise GardenError("No planting templates for %r and no generic crop to borrow from. "
                      "See `garden plant templates` for the crops that have them." % variety)


_ANCHOR = re.compile(r"^(NOW|LSF|FFF)(\d\d)$")


def shift_anchor(anchor, delta):
    """LSF27 -> LSF28 for delta 1; anything else unchanged."""
    m = _ANCHOR.match(str(anchor or ""))
    return "%s%02d" % (m.group(1), (int(m.group(2)) + delta) % 100) if m and delta else anchor


def _first_lsf(values):
    ys = [int(m.group(2)) for v in values for m in [_ANCHOR.match(str(v or ""))] if m and m.group(1) == "LSF"]
    return min(ys) if ys else None


def year_delta(con):
    """Plan year minus the templates' year (both from their first LSF anchor); 0 when either is unknown."""
    t = _first_lsf(r[0] for r in con.execute("SELECT DISTINCT anchor FROM planting_templates"))
    p = _first_lsf(r[0] for r in con.execute("SELECT a FROM settings"))
    return (p - t) if t is not None and p is not None else 0


def windows(con, crop, delta=0):
    """OrderedDict (anchor, start_method) -> template rows in order; anchors moved to the plan year by `delta`."""
    out = OrderedDict()
    for t in _rows(con, "SELECT * FROM planting_templates WHERE crop = ? ORDER BY ord", crop):
        out.setdefault((shift_anchor(t["anchor"], delta), t["start_method"]), []).append(t)
    return out


def window_label(key, rows):
    a, sm = key
    n = len({r["planting_number"] for r in rows})
    kinds = sorted({r["row_type"] for r in rows})
    return "%s (%s), %s: %d succession(s) [%s]" % (a, SEASON.get(a[:3], a), sm, n, ", ".join(kinds))


def defaults(rows):
    nums = sorted({r["planting_number"] for r in rows})
    iv = next((r["succession_interval_days"] for r in rows if isinstance(r["succession_interval_days"], (int, float))), None)
    return len(nums), iv


def plan_rows(variety, crop, key, rows, successions, interval, bags, unit=None):
    """New plantings rows (dicts) for one window. bags: the amount, in unit (bag unless given, #7)."""
    anchor, sm = key
    by_n = OrderedDict()
    for r in rows:
        by_n.setdefault(r["planting_number"], []).append(r)
    nums = list(by_n)
    first = by_n[nums[0]]
    off1 = first[0]["offset_days"] or 0
    tslug = rows[0]["planting_id"].split("|")[0]
    vslug = tslug if variety == crop else slug(variety)
    out = []
    for i in range(1, successions + 1):
        proto = by_n.get(i) or by_n[nums[-1]]
        off = off1 + (i - 1) * (interval or 0)
        if isinstance(off, float) and off.is_integer():
            off = int(off)
        pid = "%s|%s|%s|%s" % (vslug, anchor, textio.fmt(off), sm)
        for t in proto:
            suffix = t["species_variety"].split(" — ", 1)[1] if " — " in t["species_variety"] else None
            note = t["notes"]
            if note:
                note = re.sub(r"Planting \d+ of \d+\.", "Planting %d of %d." % (i, successions), note)
            out.append({"species_variety": variety + (" — " + suffix if suffix else ""), "bags_to_plant": bags,
                        "row_type": t["row_type"], "planting_number": i, "planting_id": pid,
                        "succession_interval_days": interval if successions > 1 else t["succession_interval_days"],
                        "start_method": sm, "anchor": anchor, "offset_days": off, "notes": note,
                        "days_to_harvest_override": t["days_to_harvest_override"],
                        "harvest_window_days_override": t["harvest_window_days_override"],
                        "indoor_lead_days_override": t["indoor_lead_days_override"], "status": "new",
                        "planted_date_actual": None, "unit": unit or schema.DEFAULT_UNIT})
    return out


def existing_keys(con):
    """(planting_id, planting_number, row_type) of every planting: the 'never duplicate' rule."""
    return {(r[0], r[1], r[2]) for r in con.execute("SELECT planting_id, planting_number, row_type FROM plantings")}


def insert_rows(con, variety, crop, new):
    """Insert after the last row of the variety (or of its template crop); returns the ord values used."""
    ords = [r[0] for r in con.execute("SELECT ord FROM plantings ORDER BY ord")]
    mine = [o for o, sv in con.execute("SELECT ord, species_variety FROM plantings ORDER BY ord") if crop_of(sv) in (variety, crop)]
    after = mine[-1] if mine else (ords[-1] if ords else 0)
    nxt = next((o for o in ords if o > after), None)
    gap = (nxt - after) if nxt is not None else 10 * (len(new) + 1)
    if gap < len(new) + 1:              # no room: renumber the whole table 10, 20, ...
        for i, o in enumerate(ords):
            con.execute("UPDATE plantings SET ord = ? WHERE ord = ?", (-(i + 1), o))
        con.execute("UPDATE plantings SET ord = -ord * 10")
        return insert_rows(con, variety, crop, new)
    step = gap // (len(new) + 1) if isinstance(gap, int) else gap / (len(new) + 1)
    cols = textio.table_cols("plantings")
    used = []
    for i, d in enumerate(new, start=1):
        d = dict(d, ord=after + i * step)
        used.append(d["ord"])
        con.execute("INSERT INTO plantings (%s) VALUES (%s)" % (", ".join('"%s"' % c for c in cols), ", ".join("?" * len(cols))),
                    [textio.normalise(c, d.get(c)) if c != "ord" else d["ord"] for c in cols])
    return used


# ------------------------------------------------------------------ cleanup
def changed_from_template(p, tmpl):
    if tmpl is None:
        return "no planting template (added by hand)"
    diff = [c for c in schema.TEMPLATE_COLS if c != "crop" and p.get(c) != tmpl.get(c)]
    return ("changed: " + ", ".join(diff)) if diff else None


def cleanup_plan(con):
    """(remove, keep) lists of (planting row, reason)."""
    P = _rows(con, "SELECT * FROM plantings ORDER BY ord")
    T = {tuple(t[k] for k in schema.PLANTING_KEY): t for t in _rows(con, "SELECT * FROM planting_templates")}
    enabled_ids = {p["planting_id"] for p in P if (p["bags_to_plant"] or 0) > 0}
    remove, keep = [], []
    for p in P:
        bags = p["bags_to_plant"] or 0
        why = None
        if bags > 0:
            why = "enabled"
        elif p["status"]:
            why = "status %s" % p["status"]
        elif p["planted_date_actual"]:
            why = "planted %s" % p["planted_date_actual"]
        elif p["planting_id"] in enabled_ids:
            why = "pair partner is enabled"
        else:
            why = changed_from_template(p, T.get(tuple(p[k] for k in schema.PLANTING_KEY)))
        (keep if why else remove).append((p, why))
    return remove, keep


def apply_cleanup(con, remove):
    T = {tuple(t[k] for k in schema.PLANTING_KEY) for t in _rows(con, "SELECT * FROM planting_templates")}
    tcols = textio.table_cols("planting_templates")
    top = con.execute("SELECT COALESCE(MAX(ord), 0) FROM planting_templates").fetchone()[0]
    for p, _ in remove:
        key = tuple(p[k] for k in schema.PLANTING_KEY)
        if key not in T:                    # keep its inputs as a template so `enable` can bring it back
            top += 10
            t = {c: p.get(c) for c in schema.TEMPLATE_COLS}
            t["crop"], t["ord"] = crop_of(p["species_variety"]), top
            con.execute("INSERT INTO planting_templates (%s) VALUES (%s)" % (", ".join('"%s"' % c for c in tcols),
                        ", ".join("?" * len(tcols))), [t.get(c) for c in tcols])
        con.execute("DELETE FROM plantings WHERE %s" % " AND ".join('"%s" = ?' % k for k in schema.PLANTING_KEY), key)
