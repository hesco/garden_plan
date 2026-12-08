"""Integrity checks on the database. run() returns (errors, warnings); errors make `garden data check` exit 4."""
import datetime as dt
import re
from collections import defaultdict
from . import schema
from .imp_ods import crop_of

_ANCHOR = re.compile(r"^(NOW|LSF|FFF)(\d\d)$")


def _date(s):
    try:
        return dt.date.fromisoformat(str(s)) if s is not None and re.match(r"^\d{4}-\d\d-\d\d$", str(s)) else None
    except ValueError:
        return None


def run(con, today=None):
    today = today or dt.date.today()
    errs, warns = [], []
    q = lambda s, *a: con.execute(s, a).fetchall()
    var = {r[0] for r in q("SELECT variety FROM varieties")}

    # --- planting keys
    for t in ("plantings", "planting_templates"):
        for k in schema.PLANTING_KEY:
            n = q('SELECT COUNT(*) FROM %s WHERE "%s" IS NULL OR "%s" = \'\'' % (t, k, k))[0][0]
            if n:
                errs.append("%s: %d row(s) with an empty %s (part of the planting key)" % (t, n, k))
        for r in q("SELECT %s, COUNT(*) FROM %s GROUP BY %s HAVING COUNT(*) > 1"
                   % (", ".join(schema.PLANTING_KEY), t, ", ".join(schema.PLANTING_KEY))):
            errs.append("%s: duplicate planting key %s (%d rows)" % (t, "|".join(str(x) for x in r[:4]), r[4]))

    # --- plantings reference varieties
    for (sv,) in q("SELECT DISTINCT species_variety FROM plantings ORDER BY 1"):
        if sv and crop_of(sv) not in var:
            errs.append("planting %r: crop %r missing from varieties" % (sv, crop_of(sv)))
    for (sv,) in q("SELECT DISTINCT species_variety FROM planting_templates ORDER BY 1"):
        if sv and crop_of(sv) not in var:
            warns.append("template %r: crop %r missing from varieties" % (sv, crop_of(sv)))
    for (v,) in q("SELECT variety FROM market_prices ORDER BY 1"):
        if v not in var:
            warns.append("market_prices: %r not in varieties" % v)

    # --- units (#7): a known unit; beds and rows need the variety's spacing to count plants
    spacing = {variety: value for variety, value in q("SELECT variety, spacing_in FROM varieties")}
    for sv, unit, amount in q("SELECT species_variety, unit, bags_to_plant FROM plantings ORDER BY ord"):
        if unit not in (None, "") and unit not in schema.UNITS:
            errs.append("planting %r: unit %r is not one of %s" % (sv, unit, ", ".join(schema.UNITS)))
        elif unit in ("sq_ft", "row_ft") and isinstance(amount, (int, float)) and amount > 0:
            value = spacing.get(crop_of(sv))
            if not isinstance(value, (int, float)) or value <= 0:
                warns.append("planting %r: measured in %s but its variety has no spacing_in, so it counts 0 plants"
                             % (sv, unit))

    # --- indoor-start / transplant pairs: rows sharing a planting_id (same rule as the sheet's pair_check).
    # A lone row (e.g. a transplant of bought starts) is not a pair.
    groups = defaultdict(list)
    for pid, rt, b in q("SELECT planting_id,row_type,bags_to_plant FROM plantings ORDER BY ord"):
        groups[pid].append((rt, b if isinstance(b, (int, float)) else 0))
    for pid, rows in sorted(groups.items(), key=lambda x: str(x[0])):
        if len(rows) < 2:
            continue
        types = sorted(r[0] for r in rows)
        if len(rows) > 2:
            errs.append("unmatched pair: planting_id %s is shared by %d rows (%s); a pair has 2"
                        % (pid, len(rows), ", ".join(types)))
            continue
        if types != sorted(schema.PAIR_TYPES):
            warns.append("unmatched pair: planting_id %s is shared by %s rows, expected start indoors + transplant"
                         % (pid, " + ".join(types)))
        if rows[0][1] != rows[1][1]:
            warns.append("pair out of sync: %s (%s)" % (pid, ", ".join("%s=%s" % r for r in rows)))

    # --- anchors and settings dates
    anchors = {}
    for line, a, b in q("SELECT line, a, b FROM settings ORDER BY line"):
        m = _ANCHOR.match(str(a or ""))
        if m:
            d = _date(b)
            if d is None:
                errs.append("settings line %d: anchor %s date %r is not a valid YYYY-MM-DD date" % (line, a, b))
                continue
            anchors[a] = d
            if d.year % 100 != int(m.group(2)):
                errs.append("settings line %d: anchor %s is dated %s (year does not match the anchor name)" % (line, a, d))
    if not anchors:
        warns.append("no anchors (NOW26, LSF27, ...) found in settings")
    for a, d in anchors.items():
        if a.startswith("LSF") and ("FFF" + a[3:]) in anchors and anchors["FFF" + a[3:]] <= d:
            errs.append("settings: first fall frost %s is not after last spring frost %s" % (anchors["FFF" + a[3:]], d))
    stall = {}
    for line, a, b in q("SELECT line, a, b FROM settings WHERE a LIKE '%stall_start' OR a LIKE '%stall_end' ORDER BY line"):
        d = _date(b)
        if d is None:
            errs.append("settings line %d: %s %r is not a valid date" % (line, a, b))
        else:
            stall[a] = d
    for a, d in stall.items():
        e = stall.get(a.replace("_start", "_end"))
        if a.endswith("_start") and e and e <= d:
            errs.append("settings: %s (%s) is not before its end (%s)" % (a, d, e))
    for (a,) in q("SELECT DISTINCT anchor FROM plantings WHERE anchor IS NOT NULL ORDER BY 1"):
        if anchors and a not in anchors:
            errs.append("anchor %r used by plantings but not defined in settings" % a)

    # --- status and actual dates
    for pid, n, rt, st, d in q("SELECT planting_id, planting_number, row_type, status, planted_date_actual FROM plantings "
                               "WHERE status IS NOT NULL OR planted_date_actual IS NOT NULL ORDER BY ord"):
        tag = "%s #%s %s" % (pid, n, rt)
        if st in schema.LEGACY_STATUS:
            warns.append("planting %s: status %r is the old value; use %r" % (tag, st, schema.status_from_legacy(st, rt)))
        elif st is not None and st not in schema.VALID_STATUS:
            errs.append("planting %s: unknown status %r" % (tag, st))
        if d is not None:
            dd = _date(d)
            if dd is None:
                errs.append("planting %s: planted_date_actual %r is not a valid YYYY-MM-DD date" % (tag, d))
            elif dd > today:
                warns.append("planting %s: planted_date_actual %s is in the future" % (tag, dd))
            elif anchors and not (min(anchors.values()) - dt.timedelta(days=366) <= dd <= max(anchors.values()) + dt.timedelta(days=366)):
                warns.append("planting %s: planted_date_actual %s is far outside the plan's anchor dates" % (tag, dd))

    # --- view start dates
    for sheet, cell, v in q("SELECT sheet, cell, value FROM sheet_inputs ORDER BY sheet, cell"):
        d = _date(v)
        if d is None:
            warns.append("sheet_inputs %s!%s: %r is not a date" % (sheet, cell, v))
        elif d.weekday() != 0:
            warns.append("sheet_inputs %s!%s: week start %s is not a Monday" % (sheet, cell, d))

    # --- seeds: vendors, orphan costs, placeholder prices, dates
    vend = {r[0] for r in q("SELECT vendor FROM seed_vendors")}
    for v, n in q("SELECT vendor, COUNT(*) FROM seed_costs GROUP BY vendor ORDER BY 1"):
        if v not in vend:
            errs.append("seed_costs: vendor %r (%d rows) missing from seed_vendors" % (v, n))
    for (v,) in q("SELECT DISTINCT variety FROM seed_costs WHERE variety IS NOT NULL ORDER BY 1"):
        if v not in var:
            warns.append("seed_costs: orphan cost, variety %r is not in varieties" % v)
    for r in q("SELECT variety,vendor,sku,COUNT(*) c FROM seed_costs GROUP BY variety,vendor,sku,packet_label,seed_count,"
               "observed_date HAVING c>1 ORDER BY 1,2,3"):
        warns.append("seed_costs: duplicate observation %s / %s / %s (%d rows)" % r)
    for (v,) in q("SELECT variety FROM seed_costs WHERE price_usd = 10 AND source_url LIKE '%amazon.%' ORDER BY 1"):
        warns.append("seed_costs: placeholder value? Amazon price is exactly 10.00 for %r (known parser bug, issue #5)" % v)
    for (v,) in q("SELECT variety FROM seed_costs WHERE price_usd IS NULL OR price_usd <= 0 ORDER BY 1"):
        warns.append("seed_costs: %r has no positive price" % v)
    for v, d in q("SELECT variety, observed_date FROM seed_costs ORDER BY 1"):
        dd = _date(d)
        if dd is None:
            errs.append("seed_costs: %r observed_date %r is not a valid date" % (v, d))
        elif dd > today:
            errs.append("seed_costs: %r observed on %s, which is in the future" % (v, dd))
    for v, d in q("SELECT vendor, first_recorded FROM seed_vendors WHERE first_recorded IS NOT NULL ORDER BY 1"):
        dd = _date(d)
        if dd is None or dd > today:
            errs.append("seed_vendors: %r first_recorded %r is not a valid past date" % (v, d))

    # --- placeholder values in settings
    for line, a in q("SELECT line, a FROM settings WHERE lower(a) LIKE '%placeholder%' OR lower(c) LIKE '%placeholder%' ORDER BY line"):
        warns.append("settings line %d: placeholder value(s): %s" % (line, a))

    # --- provenance
    for t, k, c, p in q("SELECT table_name, key, \"column\", provenance FROM provenance ORDER BY 1,2,3"):
        if p not in schema.VALID_PROVENANCE:
            errs.append("provenance %s/%s/%s: %r is not one of %s" % (t, k, c, p, ", ".join(sorted(schema.VALID_PROVENANCE))))
        if t not in ("varieties", "market_prices") or c not in schema.TABLES[t][1]:
            errs.append("provenance %s/%s/%s: no such table/column" % (t, k, c))
            continue
        if not q('SELECT 1 FROM %s WHERE variety = ?' % t, k):
            warns.append("provenance %s/%s/%s: row %r does not exist" % (t, k, c, k))
    have = {(t, k, c) for t, k, c in q("SELECT table_name, key, \"column\" FROM provenance")}
    missing = 0
    for row in q("SELECT %s FROM varieties" % ", ".join('"%s"' % c for c in schema.VARIETY_COLS)):
        for c, v in zip(schema.VARIETY_COLS[1:], row[1:]):
            if v is not None and c != "date_confidence" and ("varieties", row[0], c) not in have:
                missing += 1
    if missing:
        warns.append("provenance: %d variety value(s) have no provenance (treated as estimated)" % missing)

    # --- local data
    for (r,) in q("SELECT COUNT(*) FROM (SELECT sheet,key,\"column\",COUNT(*) c FROM local_data GROUP BY 1,2,3 HAVING c>1)"):
        if r:
            warns.append("local_data: %d duplicated (sheet, key, column) entries" % r)
    for t, sname in (("varieties", "Varieties"), ("market_prices", "Market Prices")):
        cols = schema.TABLES[t][1]
        rows = {r[0]: dict(zip(cols, r)) for r in q("SELECT %s FROM %s" % (", ".join('"%s"' % c for c in cols), t))}
        for k, c, v, ty in q('SELECT key, "column", value, type FROM local_data WHERE sheet = ? ORDER BY ord', sname):
            if k not in rows:
                warns.append("local_data %s/%s/%s: no such row (local_data.py reports it NOT FOUND)" % (sname, k, c))
            elif c not in cols:
                warns.append("local_data %s/%s/%s: no such input column" % (sname, k, c))
            else:
                cur = rows[k][c]
                same = (ty == "num" and isinstance(cur, (int, float)) and v is not None and float(v) == float(cur)) or \
                       (ty != "num" and (v or None) == (None if cur is None else str(cur)))
                if not same:
                    warns.append("local_data %s/%s/%s: value %r disagrees with the current value %r (a legacy build "
                                 "would write the Local data value back)" % (sname, k, c, v, cur))
    for s, k, c, rec in q("SELECT sheet, key, \"column\", recorded FROM local_data WHERE recorded IS NOT NULL ORDER BY 1,2,3"):
        dd = _date(rec)
        if dd is None or dd > today:
            warns.append("local_data %s/%s/%s: recorded %r is not a valid past date" % (s, k, c, rec))
    return errs, warns
