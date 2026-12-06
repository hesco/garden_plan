"""Map an existing garden_plan .ods workbook into the database (no LibreOffice needed)."""
import re
from .odsread import read_ods
from . import schema

SHEETS = ["Settings", "Varieties", "Market Prices", "Seed vendors", "Seed costs", "Plantings", "Local data"]


def _s(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        v = v.replace("T00:00:00", "") if re.match(r"^\d{4}-\d\d-\d\dT00:00:00$", v) else v
        return v
    return v


def _table(rows, key, cols, report, sheet):
    """Return list of dicts for data rows below the header row whose first cell == key."""
    h = next((i for i, r in enumerate(rows) if r and r[0][0] == key), None)
    if h is None:
        report.append("WARNING: sheet %s: header starting with %r not found" % (sheet, key))
        return []
    names = [c[0] for c in rows[h]]
    idx = {}
    for c in cols:
        if c in names:
            idx[c] = names.index(c)
        else:
            report.append("WARNING: sheet %s: column %r not found (left empty)" % (sheet, c))
    out = []
    for r in rows[h + 1:]:
        if not r or r[0][0] is None or r[0][0] == "":
            continue
        d = {}
        for c, j in idx.items():
            v = r[j] if j < len(r) else (None, False)
            d[c] = None if v[1] else _s(v[0])   # formula cells are not data
        out.append(d)
    return out


def read_workbook(path):
    report = []
    sheets = read_ods(path, SHEETS)
    missing = [s for s in SHEETS if s not in sheets]
    if missing:
        raise SystemExit("Workbook %s lacks sheet(s): %s" % (path, ", ".join(missing)))
    out = {}
    out["varieties"] = _table(sheets["Varieties"], "variety", schema.VARIETY_COLS, report, "Varieties")
    out["market_prices"] = _table(sheets["Market Prices"], "variety", schema.PRICE_COLS, report, "Market Prices")
    out["seed_vendors"] = _table(sheets["Seed vendors"], "vendor", schema.VENDOR_COLS, report, "Seed vendors")
    out["seed_costs"] = _table(sheets["Seed costs"], "observed_date", schema.COST_COLS, report, "Seed costs")
    out["plantings"] = _table(sheets["Plantings"], "species_variety", schema.PLANTING_COLS, report, "Plantings")
    out["local_data"] = _table(sheets["Local data"], "sheet", schema.LOCAL_COLS, report, "Local data")
    st = []
    for i, r in enumerate(sheets["Settings"]):
        if not r:
            continue
        cells = (r + [(None, False)] * 3)[:3]
        a, b, c = [(_s(x[0])) for x in cells]
        fc = "".join(n for n, x in zip("abc", cells) if x[1])
        for n, x in zip("abc", cells):
            if x[1]:
                if n == "a": a = None
                elif n == "b": b = None
                else: c = None
        st.append({"line": i + 1, "a": a, "b": b, "c": c, "formula_cols": fc or None})
    out["settings"] = st
    return out, report


def to_rows(name, items):
    """dicts -> tuples in table column order, assigning ord where the table has one."""
    from .textio import table_cols, coerce
    cols = table_cols(name)
    rows = []
    for i, d in enumerate(items):
        d = dict(d)
        if "ord" in cols:
            d["ord"] = 10 * (i + 1)
        row = []
        for c in cols:
            v = d.get(c)
            if isinstance(v, str):
                v = coerce(c, v) if c not in schema.TEXT_COLS else v
            row.append(v)
        rows.append(tuple(row))
    return rows


def templates_from_plantings(items):
    out = []
    for d in items:
        t = {c: d.get(c) for c in schema.TEMPLATE_COLS}
        t["crop"] = str(d["species_variety"]).split(" — ")[0]
        out.append(t)
    return out
