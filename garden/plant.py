"""`garden plant`: what is in the plan. Rows come from planting templates; nothing here needs LibreOffice.

A window is (anchor, start_method) within a crop's templates, e.g. FFF27 / direct. Its successions are numbered
1..N and spaced by the interval: offset_n = offset_1 + (n - 1) * interval. A succession is one row (direct sow,
lone transplant of bought starts, tubers, ...) or a start-indoors + transplant pair sharing one planting_id."""
import datetime as dt, json, os, re
from collections import OrderedDict
from . import schema, textio
from .db import GardenError
from .plant_bags import whole_bags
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
    if variety in crops and not only_variety_windows(con, variety):
        return variety, "own templates"
    crops.pop(variety, None)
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
    # 4. none: windows estimated from the variety's own values (#292), never a refusal (rule 9)
    return variety, ESTIMATED_HOW


_ANCHOR = re.compile(r"^(NOW|LSF|FFF)(\d\d)$")


def shift_anchor(anchor, delta):
    """LSF27 -> LSF28 for delta 1; anything else unchanged."""
    m = _ANCHOR.match(str(anchor or ""))
    return "%s%02d" % (m.group(1), (int(m.group(2)) + delta) % 100) if m and delta else anchor


def _first_lsf(values):
    ys = [int(m.group(2)) for v in values for m in [_ANCHOR.match(str(v or ""))] if m and m.group(1) == "LSF"]
    return min(ys) if ys else None


def indoor_lead_days(connection, variety):
    """The variety's days from sowing indoors to transplanting, or None when it has none."""
    found = connection.execute("SELECT indoor_lead_days FROM varieties WHERE variety = ?", (variety,)).fetchone()
    return number_or_none(found[0]) if found else None


def year_delta(con):
    """Plan year minus the templates' year (both from their first LSF anchor); 0 when either is unknown."""
    t = _first_lsf(r[0] for r in con.execute("SELECT DISTINCT anchor FROM planting_templates"))
    p = _first_lsf(r[0] for r in con.execute("SELECT a FROM settings"))
    return (p - t) if t is not None and p is not None else 0


def windows(con, crop, delta=0):
    """OrderedDict (anchor, start_method) -> template rows in order; anchors moved to the plan year by `delta`.
    A crop with no templates gets windows estimated from its values (estimated_windows, #292)."""
    hidden = window_ids(con, HIDDEN)
    out = OrderedDict()
    for t in _rows(con, "SELECT * FROM planting_templates WHERE crop = ? ORDER BY ord", crop):
        if t["planting_id"] in hidden:
            continue
        out.setdefault((shift_anchor(t["anchor"], delta), t["start_method"]), []).append(t)

    if not out:
        return estimated_windows(con, crop, delta)

    return out


def windows_for_variety(con, variety, crop, delta=0):
    """The windows a variety can be enabled in: its crop's (windows()), plus the ones the gardener added for this
    variety alone (#293), which come first."""
    own = OrderedDict()
    if crop != variety:
        hidden = window_ids(con, HIDDEN)
        for t in _rows(con, "SELECT * FROM planting_templates WHERE crop = ? ORDER BY ord", variety):
            if t["planting_id"] not in hidden:
                own.setdefault((shift_anchor(t["anchor"], delta), t["start_method"]), []).append(t)

    own.update((key, rows) for key, rows in windows(con, crop, delta).items() if key not in own)
    return own


# ------------------------------------------------------------------ windows for a crop with no templates (#292)
ESTIMATED_HOW = "estimated windows (no planting templates for this crop; worked out from its values)"
FROST_TENDER_AT_F = 32
AFTER_LAST_FROST_DAYS = 14
BEFORE_LAST_FROST_DAYS = 28
FALL_MARGIN_DAYS = 21


def is_estimated(window_rows):
    """True when a window's rows were estimated rather than read from the planting templates."""
    return any(row.get("estimated") for row in window_rows)


def number_or_none(value):
    """A number from a varieties cell (12, "12", 12.0), or None for blanks and text such as "n/a"."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def templates_year(con):
    """The two-digit year the planting templates are written for (their first LSF anchor), else the plan's."""
    year = _first_lsf(row[0] for row in con.execute("SELECT DISTINCT anchor FROM planting_templates"))
    if year is None:
        year = _first_lsf(row[0] for row in con.execute("SELECT a FROM settings"))
    return year if year is not None else dt.date.today().year % 100


def estimated_plan(values):
    """[(season anchor prefix, offset days, start method, why)] for a crop from its values alone.

    Frost-tender crops (cold-hardy to 32 F or above, or unknown) go out two weeks after the last spring frost;
    hardier ones get a spring sowing four weeks before it and a fall sowing timed to mature before the first fall
    frost. A crop with an indoor lead time is started indoors and transplanted; otherwise it is sown direct."""
    cold_hardy = number_or_none(values.get("cold_hardy_to_F"))
    indoor_lead = number_or_none(values.get("indoor_lead_days"))
    days_to_harvest = number_or_none(values.get("days_to_harvest"))
    method = "transplant" if indoor_lead else "direct"

    if cold_hardy is None or cold_hardy >= FROST_TENDER_AT_F:
        why = "frost-tender: out %d days after the last spring frost" % AFTER_LAST_FROST_DAYS
        return [("LSF", AFTER_LAST_FROST_DAYS, method, why)]

    plan = [("LSF", -BEFORE_LAST_FROST_DAYS, method,
             "frost-hardy (to %d F): out %d days before the last spring frost" % (cold_hardy, BEFORE_LAST_FROST_DAYS))]

    if days_to_harvest:
        fall_offset = -int(days_to_harvest + FALL_MARGIN_DAYS)
        plan.append(("FFF", fall_offset, method,
                     "fall: %d days to harvest, plus %d, before the first fall frost" % (days_to_harvest, FALL_MARGIN_DAYS)))

    return plan


def estimated_rows(variety, anchor, offset, method, why, indoor_lead):
    """Template-shaped rows for one estimated window: a direct sowing, or a start-indoors row and its transplant."""
    planting_id = "%s|%s|%d|%s" % (slug(variety), anchor, offset, method)
    note = ("ESTIMATED window (#292): %s has no planting templates, so this is worked out from its values (%s%s). "
            "Check it against the seed packet." % (variety, why,
                                                   "; started indoors %d days ahead" % indoor_lead if indoor_lead else ""))

    parts = [("seed", "start indoors"), ("starts", "transplant")] if method == "transplant" else [("seed", "direct sow")]
    rows = []
    for label, row_type in parts:
        rows.append({"ord": None, "crop": variety, "species_variety": "%s — %s" % (variety, label),
                     "row_type": row_type, "planting_number": 1, "planting_id": planting_id,
                     "succession_interval_days": None, "start_method": method, "anchor": anchor,
                     "offset_days": offset, "notes": note, "days_to_harvest_override": None,
                     "harvest_window_days_override": None,
                     "indoor_lead_days_override": int(indoor_lead) if indoor_lead and method == "transplant" else None,
                     "estimated": True})
    return rows


def estimated_windows(con, variety, delta=0):
    """Windows for a variety whose crop has no planting templates, estimated from its row in varieties; empty when
    the variety isn't there either."""
    found = _rows(con, "SELECT * FROM varieties WHERE variety = ?", variety)
    if not found:
        return OrderedDict()

    values = found[0]
    indoor_lead = number_or_none(values.get("indoor_lead_days"))
    year = templates_year(con)

    out = OrderedDict()
    for prefix, offset, method, why in estimated_plan(values):
        anchor = shift_anchor("%s%02d" % (prefix, year), delta)
        out[(anchor, method)] = estimated_rows(variety, anchor, offset, method, why, indoor_lead)

    return out


ANCHOR_WORDS = {"LSF": "last spring frost", "FFF": "first fall frost"}
START_WORDS = {"transplant": "plant out", "direct": "sow direct", "crown": "plant crowns", "cutting": "plant cuttings",
               "tuber": "plant tubers", "division": "plant divisions"}


def planting_words(planting_id):
    """When a planting goes in, in words: 'kale|LSF27|-21|transplant' is 'plant out 3 weeks before last spring frost,
    2027'. A planting_id that doesn't follow slug|anchor|offset|start_method comes back as it is (#353)."""
    parts = planting_id.split("|")
    if len(parts) != 4:
        return planting_id

    _, anchor, offset_text, start_method = parts
    season, year_digits = anchor[:3], anchor[3:]
    how = START_WORDS.get(start_method, start_method.replace("_", " ").replace("-", " "))
    year = " (20%s)" % year_digits if year_digits.isdigit() else ""

    if season not in ANCHOR_WORDS:
        return "%s now, this winter%s" % (how, year)

    try:
        offset_days = int(float(offset_text))
    except ValueError:
        return "%s near the %s%s" % (how, ANCHOR_WORDS[season], year)

    return "%s %s the %s%s" % (how, offset_in_words(offset_days), ANCHOR_WORDS[season], year)


def offset_in_words(offset_days):
    """'at', '3 weeks before', '10 days after': whole weeks said as weeks."""
    if offset_days == 0:
        return "at"

    side = "before" if offset_days < 0 else "after"
    days = abs(offset_days)
    if days % 7 == 0:
        weeks = days // 7
        return "%d week%s %s" % (weeks, "" if weeks == 1 else "s", side)
    return "%d day%s %s" % (days, "" if days == 1 else "s", side)


def window_label(key, rows):
    a, sm = key
    n = len({r["planting_number"] for r in rows})
    kinds = sorted({r["row_type"] for r in rows})
    return "%s (%s), %s: %d succession(s) [%s]" % (a, SEASON.get(a[:3], a), sm, n, ", ".join(kinds))


def defaults(rows):
    nums = sorted({r["planting_number"] for r in rows})
    iv = next((r["succession_interval_days"] for r in rows if isinstance(r["succession_interval_days"], (int, float))), None)
    return len(nums), iv


def plan_rows(variety, crop, key, rows, successions, interval, bags):
    """New plantings rows (dicts) for one window."""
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
            out.append({"species_variety": variety + (" — " + suffix if suffix else ""),
                        "bags_to_plant": whole_bags(bags) if bags is not None else bags,
                        "row_type": t["row_type"], "planting_number": i, "planting_id": pid,
                        "succession_interval_days": interval if successions > 1 else t["succession_interval_days"],
                        "start_method": sm, "anchor": anchor, "offset_days": off, "notes": note,
                        "days_to_harvest_override": t["days_to_harvest_override"],
                        "harvest_window_days_override": t["harvest_window_days_override"],
                        "indoor_lead_days_override": t["indoor_lead_days_override"],
                        "status": "planned" if bags else "new",
                        "planted_date_actual": None})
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


# ------------------------------------------------------------------------------------------------ the gardener's answers
# What `garden init` asked (garden.toml [growing]) applied to the planting templates (#47). Data, not printing, so a
# GUI can show the same filtered list with the same reasons.
NOT_FROM_SEED = {"slip", "cutting", "crown", "tuber"}       # start methods that need bought plant material


def growing_preferences(data_folder):
    """{"medium", "bag_sizes", "perennials", "start_from"} from the garden's garden.toml, defaults where unset."""
    from . import config
    workspace = paths._ws_of(data_folder)
    settings = {}
    if workspace:
        try:
            settings = config.read(os.path.join(workspace, paths.CONFIG_NAME))
        except (OSError, ValueError):
            settings = {}
    preferences = {}
    for name in ("medium", "bag_sizes", "perennials", "start_from"):
        key = "growing." + name
        preferences[name] = config.get(settings, key, config.KEYS[key][1])
    return preferences


def is_perennial(annual_perennial):
    """Perennials stay in their bag for years; "tender perennial (grown as annual)" and "annual (...)" do not."""
    return str(annual_perennial or "").strip().lower().startswith("perennial")


def template_choices(con, preferences, delta=0):
    """Every crop's planting windows judged against the gardener's answers:
    [{"crop", "window": (anchor, start_method), "rows", "included", "preferred", "reasons": [why left out],
      "warnings": [what to watch]}], in template order."""
    varieties = {row["variety"]: row for row in _rows(con, "SELECT * FROM varieties")}
    crops = [crop for (crop,) in con.execute("SELECT crop FROM planting_templates GROUP BY crop ORDER BY MIN(ord)")]
    choices = []
    for crop in crops:
        variety = varieties.get(crop, {})
        crop_windows = windows(con, crop, delta)
        for window, rows in crop_windows.items():
            choices.append(judge_window(crop, window, rows, variety, preferences, crop_windows))
    return choices


def judge_window(crop, window, rows, variety, preferences, crop_windows):
    _, start_method = window
    reasons = []
    warnings = []

    if preferences.get("perennials") is False and is_perennial(variety.get("annual_perennial")):
        reasons.append("perennial (garden.toml: perennials = no)")

    start_from = preferences.get("start_from") or "both"
    methods = {method for _, method in crop_windows}
    preferred = True
    if start_from == "starts" and "transplant" in methods:
        preferred = start_method == "transplant"
    elif start_from == "seed" and "direct" in methods:
        preferred = start_method == "direct"
    if start_from == "seed" and start_method in NOT_FROM_SEED:
        warnings.append("grown from %ss, not seed: you will need to buy or root them" % start_method)

    if preferences.get("medium") == "ground":
        warnings.append("in-ground beds: bag sizes and bag counts do not apply yet (#7); bags_to_plant counts plantings")
    else:
        warnings.extend(bag_size_warnings(variety, preferences.get("bag_sizes") or []))

    return {"crop": crop, "window": window, "rows": rows, "included": not reasons, "preferred": preferred,
            "reasons": reasons, "warnings": warnings}


def bag_size_warnings(variety, owned_sizes):
    """Shopping advice, not a limit (#72): each crop is planned in the bag that suits it best; a size you do not own
    yet is something to buy, never a reason to plant it smaller."""
    best = variety.get("bag_size_preferred_gal")
    if not isinstance(best, (int, float)) or best in owned_sizes:
        return []
    return ["grows best in %g gal bags, a size you do not have yet: on your shopping list" % best]


# ------------------------------------------------------------------------------------------------ the plant endpoints
# The logic of `plant enable`, `disable` and `status` as functions (#52): they return the rows involved and change
# the database only when told to; the command modules confirm and print.
def enabled_rows(con, variety):
    """(species_variety, row_type, planting_number, planting_id, bags) of a variety's rows with bags above 0."""
    if not con.execute("SELECT COUNT(*) FROM plantings WHERE species_variety = ? OR species_variety LIKE ?",
                       (variety, variety + " — %")).fetchone()[0]:
        raise GardenError("No plantings for %r." % variety)
    return con.execute("SELECT species_variety, row_type, planting_number, planting_id, bags_to_plant FROM plantings "
                       "WHERE (species_variety = ? OR species_variety LIKE ?) AND COALESCE(bags_to_plant, 0) <> 0 "
                       "ORDER BY ord", (variety, variety + " — %")).fetchall()


def disable_variety(con, variety):
    """Set every row of a variety to 0 bags. Returns the rows it changed (as enabled_rows gave them)."""
    rows = enabled_rows(con, variety)
    with con:
        con.execute("UPDATE plantings SET bags_to_plant = 0 WHERE (species_variety = ? OR species_variety LIKE ?) "
                    "AND COALESCE(bags_to_plant, 0) <> 0", (variety, variety + " — %"))
    return rows


def status_rows(con, planting_id, status, date=None, row_type=None, number=None):
    """Check a status change and find its rows: (where clause, parameters, [(species_variety, row_type,
    planting_number, status)]). status "none" clears it."""
    if status in schema.LEGACY_STATUS:
        raise GardenError("'%s' is no longer used: use direct-sown (sown in the bag) or transplanted" % status)
    if status not in schema.VALID_STATUS and status != "none":
        raise GardenError("status must be one of: %s, none" % ", ".join(schema.STATUS_ORDER))
    if date:
        try:
            dt.date.fromisoformat(date)
        except ValueError:
            raise GardenError("--date must be YYYY-MM-DD")
    conditions, parameters = ["planting_id = ?"], [planting_id]
    for column, value in (("row_type", row_type), ("planting_number", number)):
        if value is not None:
            conditions.append("%s = ?" % column)
            parameters.append(value)
    where = " AND ".join(conditions)
    rows = con.execute("SELECT species_variety, row_type, planting_number, status FROM plantings WHERE %s ORDER BY ord"
                       % where, parameters).fetchall()
    if not rows:
        raise GardenError("No planting %r%s. `garden plant list` shows planting ids." % (
            planting_id, " with those filters" if len(conditions) > 1 else ""))
    return where, parameters, rows


def set_status(con, planting_id, status, date=None, row_type=None, number=None):
    """Record progress on a planting (both rows of a pair unless row_type/number pick one). Returns the rows as they
    were."""
    where, parameters, rows = status_rows(con, planting_id, status, date, row_type, number)
    new_status = None if status == "none" else status
    with con:
        con.execute("UPDATE plantings SET status = ?%s WHERE %s" % (", planted_date_actual = ?" if date else "", where),
                    [new_status] + ([date] if date else []) + parameters)
    return rows


def matching_windows(windows_by_key, window=None, start_method=None):
    """The windows that fit the choices given (all of them when none is given). GardenError when a named window
    does not exist."""
    keys = list(windows_by_key)
    if window:
        keys = [key for key in keys if key[0] == window and (not start_method or key[1] == start_method)]
        if not keys:
            raise GardenError("No %s window%s. Windows: %s" % (
                window, " with start method " + start_method if start_method else "",
                "; ".join("%s/%s" % key for key in windows_by_key)))
        return keys[:1]
    if start_method:
        keys = [key for key in keys if key[1] == start_method] or keys
    return keys


def enable_plan(con, variety, crop, window_key, window_rows, successions, interval, bags=0):
    """The rows enabling a variety in one window would make: (all planned rows, the ones not yet in the plan)."""
    if successions < 1:
        raise GardenError("successions must be at least 1")
    if successions > 1 and not interval:
        raise GardenError("successions > 1 need an --interval")
    planned = plan_rows(variety, crop, window_key, window_rows, successions, interval, bags or 0)
    present = existing_keys(con)
    new = [row for row in planned if (row["planting_id"], row["planting_number"], row["row_type"]) not in present]
    return planned, new


# ------------------------------------------------------------------ windows the gardener adds, changes, removes (#293)
# Recorded in the provenance table: (planting_templates, planting_id, column) with provenance "user". Shipped rows
# are never changed in place (rule 4): a shipped window the gardener changes or removes is hidden, and comes back
# when they add it again.
FOR_CROP = "window:crop"
FOR_VARIETY = "window:variety"
HIDDEN = "window:hidden"
WINDOW_KINDS = {"crop": FOR_CROP, "variety": FOR_VARIETY}
SEASON_ANCHORS = ("NOW", "LSF", "FFF")


def window_ids(con, column):
    """The planting_ids of template rows recorded with this provenance column (FOR_CROP, FOR_VARIETY, HIDDEN)."""
    try:
        return {row[0] for row in con.execute("SELECT key FROM provenance WHERE table_name = 'planting_templates' "
                                              "AND \"column\" = ?", (column,))}
    except Exception:
        return set()


def gardeners_window_ids(con):
    """Every planting_id the gardener added, for a crop or for one variety."""
    return window_ids(con, FOR_CROP) | window_ids(con, FOR_VARIETY)


def only_variety_windows(con, crop):
    """True when every template row of `crop` is a window the gardener added for that variety alone."""
    ids = {row[0] for row in con.execute("SELECT planting_id FROM planting_templates WHERE crop = ?", (crop,))}
    return bool(ids) and ids <= window_ids(con, FOR_VARIETY)


def window_target(con, kind, variety, ref_json=None):
    """The crop name a window is stored under: the variety itself ("variety"), or the crop whose templates it
    borrows ("crop"; the variety itself when it borrows none)."""
    if kind not in WINDOW_KINDS:
        raise GardenError("a window belongs to a crop or a variety, not %r" % kind)
    if kind == "variety":
        return variety
    crop, how = resolve(con, variety, ref_json)
    return variety if how == ESTIMATED_HOW else crop


def check_anchor(anchor):
    if not _ANCHOR.match(str(anchor or "")):
        raise GardenError("a window's anchor is NOWyy, LSFyy or FFFyy (now, the last spring frost, the first fall "
                          "frost; e.g. LSF27), not %r" % anchor)


def window_rows(con, crop, anchor, delta=0):
    """The template rows of one window of a crop, the hidden ones included: [(row, hidden?)]."""
    hidden = window_ids(con, HIDDEN)
    base_anchor = shift_anchor(anchor[0], -delta)
    rows = _rows(con, "SELECT * FROM planting_templates WHERE crop = ? AND anchor = ? AND start_method = ? ORDER BY ord",
                 crop, base_anchor, anchor[1])
    return [(row, row["planting_id"] in hidden) for row in rows]


def new_window_rows(con, crop, anchor, offset, method, successions=1, interval=None, indoor_lead=None, note=None):
    """Template rows for a window the gardener adds: per succession, a direct sowing (or crowns, tubers ...), or a
    start-indoors row and its transplant row."""
    if successions < 1:
        raise GardenError("successions must be at least 1")
    if successions > 1 and not interval:
        raise GardenError("successions > 1 need an --interval")

    top = con.execute("SELECT COALESCE(MAX(ord), 0) FROM planting_templates").fetchone()[0]
    note = note or "Window added by the gardener (#293)."
    known = con.execute("SELECT planting_id FROM planting_templates WHERE crop = ? ORDER BY ord LIMIT 1", (crop,)).fetchone()
    crop_slug = known[0].split("|")[0] if known else slug(crop)
    rows = []
    for number in range(1, successions + 1):
        start = offset + (number - 1) * (interval or 0)
        planting_id = "%s|%s|%s|%s" % (crop_slug, anchor, textio.fmt(start), method)
        if method == "transplant":
            parts = [("seed", "start indoors"), ("starts", "transplant")]
        elif method == "direct":
            parts = [("seed", "direct sow")]
        else:
            parts = [(method, "plant " + method)]
        for label, row_type in parts:
            top += 10
            rows.append({"ord": top, "crop": crop, "species_variety": "%s — %s" % (crop, label), "row_type": row_type,
                         "planting_number": number, "planting_id": planting_id,
                         "succession_interval_days": interval if successions > 1 else None, "start_method": method,
                         "anchor": anchor, "offset_days": start, "notes": note, "days_to_harvest_override": None,
                         "harvest_window_days_override": None,
                         "indoor_lead_days_override": indoor_lead if method == "transplant" else None})
    return rows


def record_window(con, planting_id, column, source):
    con.execute("INSERT OR REPLACE INTO provenance (table_name, key, \"column\", provenance, source) "
                "VALUES ('planting_templates', ?, ?, 'user', ?)", (planting_id, column, source))


def forget_window(con, planting_id):
    con.execute("DELETE FROM provenance WHERE table_name = 'planting_templates' AND key = ? "
                "AND \"column\" IN (?, ?, ?)", (planting_id, FOR_CROP, FOR_VARIETY, HIDDEN))


def add_window(con, kind, crop, anchor, offset, method, successions=1, interval=None, indoor_lead=None, delta=0):
    """Add a window to a crop (or to one variety: kind "variety", crop = the variety). A shipped window the gardener
    hid comes back instead of being copied. Returns ("added" or "restored", the rows). The importable endpoint."""
    check_anchor(anchor)
    base_anchor = shift_anchor(anchor, -delta)
    existing = window_rows(con, crop, (anchor, method), delta)
    hidden_rows = [row for row, hidden in existing if hidden]
    first_hidden = [row for row in hidden_rows if row["planting_number"] == min(r["planting_number"] for r in hidden_rows)]
    hidden_same = hidden_rows if first_hidden and first_hidden[0]["offset_days"] == offset else []
    if hidden_same:
        for row in hidden_same:
            forget_window(con, row["planting_id"])
        return "restored", hidden_same
    if any(not hidden for _row, hidden in existing):
        raise GardenError("%s already has a %s/%s window: change it with `garden plant window edit`" % (crop, anchor, method))

    rows = new_window_rows(con, crop, base_anchor, offset, method, successions, interval, indoor_lead)
    columns = textio.table_cols("planting_templates")
    for row in rows:
        con.execute("INSERT INTO planting_templates (%s) VALUES (%s)" % (", ".join('"%s"' % c for c in columns),
                    ", ".join("?" * len(columns))), [textio.normalise(c, row.get(c)) for c in columns])
        record_window(con, row["planting_id"], WINDOW_KINDS[kind], "added by the gardener for this %s (#293)" % kind)
    return "added", rows


def delete_window(con, crop, anchor, method, delta=0):
    """Remove a window: the gardener's own rows are deleted; a shipped window is hidden (it comes back with
    `window add` of the same window). Returns ("deleted" or "hidden", the rows). The importable endpoint."""
    rows = [row for row, hidden in window_rows(con, crop, (anchor, method), delta) if not hidden]
    if not rows:
        raise GardenError("%s has no %s/%s window. `garden plant templates` lists its windows." % (crop, anchor, method))

    mine = gardeners_window_ids(con)
    if all(row["planting_id"] in mine for row in rows):
        for row in rows:
            con.execute("DELETE FROM planting_templates WHERE crop = ? AND planting_id = ?", (crop, row["planting_id"]))
            forget_window(con, row["planting_id"])
        return "deleted", rows

    for row in rows:
        record_window(con, row["planting_id"], HIDDEN, "hidden by the gardener (#293); `garden plant window add` "
                                                       "of the same window brings it back")
    return "hidden", rows


def edit_window(con, kind, crop, anchor, method, new_anchor=None, new_offset=None, new_method=None, successions=None,
                interval=None, indoor_lead=None, delta=0):
    """Change a window: removed as delete_window() does, then added with the new values (the old ones where none
    is given). Returns (what happened to the old one, the new rows). The importable endpoint."""
    old = [row for row, hidden in window_rows(con, crop, (anchor, method), delta) if not hidden]
    if not old:
        raise GardenError("%s has no %s/%s window. `garden plant templates` lists its windows." % (crop, anchor, method))

    numbers = sorted({row["planting_number"] for row in old})
    first = [row for row in old if row["planting_number"] == numbers[0]][0]
    old_interval = next((row["succession_interval_days"] for row in old if row["succession_interval_days"]), None)
    old_lead = next((row["indoor_lead_days_override"] for row in old if row["indoor_lead_days_override"]), None)

    unchanged = ((new_anchor or anchor), (first["offset_days"] if new_offset is None else new_offset),
                 (new_method or method)) == (anchor, first["offset_days"], method)
    if unchanged:
        raise GardenError("nothing to change: give a new --offset, --to-window or --to-start-method (successions "
                          "and their interval are chosen when you enable it: `garden plant enable --successions`)")

    what, _ = delete_window(con, crop, anchor, method, delta)
    _, rows = add_window(con, kind, crop, new_anchor or anchor,
                         first["offset_days"] if new_offset is None else new_offset, new_method or method,
                         successions or len(numbers), interval or old_interval, indoor_lead or old_lead, delta)
    return what, rows
