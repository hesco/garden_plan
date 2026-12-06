import re
from collections import defaultdict
from . import schema


def run(con):
    errs, warns = [], []
    q = lambda s, *a: con.execute(s, a).fetchall()
    # plantings reference varieties
    var = {r[0] for r in q("SELECT variety FROM varieties")}
    for (sv,) in q("SELECT species_variety FROM plantings"):
        crop = sv.split(" — ")[0]
        if crop not in var:
            errs.append("planting %r: crop %r missing from varieties" % (sv, crop))
    # pairs
    groups = defaultdict(list)
    for pid, rt, sv, n, b in q("SELECT planting_id,row_type,species_variety,planting_number,bags_to_plant FROM plantings"):
        groups[pid].append((rt, sv, n, b or 0))
    half = 0
    for pid, rows in sorted(groups.items()):
        types = {r[0] for r in rows}
        if len(rows) == 2 and {"start indoors", "transplant"} <= types:
            if (rows[0][3] > 0) != (rows[1][3] > 0):
                half += 1
                warns.append("half-enabled pair: %s (%s)" % (pid, ", ".join("%s=%s" % (r[0], r[3]) for r in rows)))
    # anchors
    anchors = {r[0] for r in q("SELECT a FROM settings") if r[0] and re.match(r"^[A-Z]{3}\d\d$", str(r[0]))}
    if anchors:
        for (a,) in q("SELECT DISTINCT anchor FROM plantings WHERE anchor IS NOT NULL"):
            if a not in anchors:
                errs.append("anchor %r used by plantings but not defined in settings" % a)
    else:
        warns.append("no anchors found in settings")
    # status and dates
    for pid, st, d in q("SELECT planting_id,status,planted_date_actual FROM plantings WHERE status IS NOT NULL OR planted_date_actual IS NOT NULL"):
        if st is not None and st not in schema.VALID_STATUS:
            errs.append("planting %s: unknown status %r" % (pid, st))
        if d is not None and not re.match(r"^\d{4}-\d\d-\d\d$", str(d)):
            errs.append("planting %s: planted_date_actual %r is not YYYY-MM-DD" % (pid, d))
    # seed tables
    vend = {r[0] for r in q("SELECT vendor FROM seed_vendors")}
    for v, n in q("SELECT vendor, COUNT(*) FROM seed_costs GROUP BY vendor"):
        if v not in vend:
            errs.append("seed_costs: vendor %r (%d rows) missing from seed_vendors" % (v, n))
    for r in q("SELECT variety,vendor,sku,packet_label,seed_count,observed_date,COUNT(*) c FROM seed_costs GROUP BY 1,2,3,4,5,6 HAVING c>1"):
        warns.append("seed_costs: duplicate observation %s / %s / %s" % r[:3])
    for v, p, u in q("SELECT variety, price_usd, source_url FROM seed_costs WHERE price_usd IS NOT NULL AND price_usd=10 AND source_url LIKE '%amazon.%'"):
        warns.append("seed_costs: Amazon price is exactly 10.00 for %r (known parser bug, see docs/issues/005)" % v)
    for (v,) in q("SELECT DISTINCT variety FROM seed_costs WHERE variety IS NOT NULL"):
        if v not in var:
            warns.append("seed_costs: variety %r not in varieties" % v)
    for (r,) in q("SELECT COUNT(*) FROM (SELECT sheet,key,\"column\",COUNT(*) c FROM local_data GROUP BY 1,2,3 HAVING c>1)"):
        if r:
            warns.append("local_data: %d duplicated (sheet,key,column) entries" % r)
    # dates in settings
    return errs, warns
