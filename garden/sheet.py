"""`garden sheet`: the workbook is generated from the database and a template; edits are pulled back by key.

template  A copy of a garden_plan workbook with every input cell cleared. Formulas, charts, layout, conditional
          formats and the pair macro stay. Its layout (header rows, data rows, per-row formula columns) is stored
          in the document property `garden_template`.
build     template + database -> workbook. Rows are written in database order; per-row formulas are copied from the
          template's prototype row to every row (so all rows carry the same, newest formula); rows are added when
          the database has more than the template; estimated values get the orange italic marker; LibreOffice
          recalculates; the file is stamped (`garden_build` = hash of the database text).
pull      workbook -> database, by key, without LibreOffice. Refuses when the database changed after the build.
"""
import datetime as dt
import hashlib, json, os, re, shutil, zipfile
import xml.etree.ElementTree as ET
from . import db, schema, textio, imp_ods
from .db import GardenError
from .odsread import read_ods

ORANGE = 0xC55A11
EPOCH = dt.date(1899, 12, 30)
ISO = re.compile(r"^\d{4}-\d\d-\d\d$")

# table -> (sheet, first header cell, date columns)
SHEET_TABLES = {
    "varieties":     ("Varieties", "variety", ()),
    "market_prices": ("Market Prices", "variety", ()),
    "seed_vendors":  ("Seed vendors", "vendor", ("first_recorded",)),
    "seed_costs":    ("Seed costs", "observed_date", ("observed_date",)),
    "plantings":     ("Plantings", "species_variety", ("planted_date_actual",)),
    "local_data":    ("Local data", "sheet", ()),
}
TEXT_ONLY = {"local_data"}                 # local_data.py writes every Local data cell as text
PULL_PLANTING_COLS = ["bags_to_plant", "status", "planted_date_actual", "notes", "days_to_harvest_override",
                      "harvest_window_days_override", "indoor_lead_days_override"]
PROP_TEMPLATE, PROP_BUILD = "garden_template", "garden_build"
CLEAR = 1 | 2 | 4                           # VALUE | DATETIME | STRING: keeps formulas, formats, notes
DRAFT_STYLE, DRAFT_COLOR = "GP_Draft", 0xFFE699   # light amber: a row added by `garden plant enable`, not yet decided
KEEP_ROWS = {"market_prices"}               # its rows 5-9 also hold the placeholder stats block: never delete rows


# ------------------------------------------------------------------ helpers (no UNO)
def db_hash(con):
    h = hashlib.sha256()
    for rel, text in sorted(textio.render_all(con).items()):
        h.update(rel.encode() + b"\0" + text.encode() + b"\0")
    return h.hexdigest()[:16]


def user_props(path):
    """Document user-defined properties of an .ods (meta.xml), no UNO needed."""
    with zipfile.ZipFile(path) as z:
        if "meta.xml" not in z.namelist():
            return {}
        root = ET.fromstring(z.read("meta.xml"))
    out = {}
    for e in root.iter("{urn:oasis:names:tc:opendocument:xmlns:meta:1.0}user-defined"):
        out[e.get("{urn:oasis:names:tc:opendocument:xmlns:meta:1.0}name")] = e.text or ""
    return out


def serial(iso):
    return float((dt.date.fromisoformat(iso) - EPOCH).days)


def default_out(root, con):
    years = sorted(int(a[3:]) for (a,) in con.execute("SELECT a FROM settings") if a and re.match(r"^LSF\d\d$", str(a)))
    year = 2000 + years[0] if years else dt.date.today().year + 1
    return os.path.join(root, "local", "out", "garden_plan_%d.ods" % year)


def default_template(root):
    """Where the garden's own workbook template lives (and where `garden sheet template` writes one)."""
    return os.path.join(root, "templates", "workbook.ods")


def template_to_build_from(root):
    """The garden's own template, else the one shipped with the program (a data folder made by `garden data
    import-ods` alone has no templates/). Only for reading: `sheet template` writes to default_template."""
    from . import paths
    own = default_template(root)
    return own if os.path.exists(own) else os.path.join(paths.shipped_data(), "templates", "workbook.ods")


def range_limits(path):
    """{sheet name: smallest end row of an absolute range like $Sheet.$A$5:.$A$398 used in any formula}."""
    with zipfile.ZipFile(path) as z:
        xml = z.read("content.xml").decode("utf-8")
    lim = {}
    for m in re.finditer(r"\[\$'?([^.'\]]+)'?\.\$?[A-Z]+\$?\d+:\.\$?[A-Z]+\$(\d+)\]", xml):
        name, end = m.group(1), int(m.group(2))
        lim[name] = min(lim.get(name, end), end)
    return lim


def range_limits_doc(doc, sheet_name, limits):
    """End row (1-based) of the other sheets' ranges over sheet_name, after rows were removed in this build."""
    lim = limits.get(sheet_name)
    if lim is None:
        return None
    try:   # Weekly reads Plantings!...$5:$N: find N in the live document (it shrinks when rows are removed)
        import re as _re
        wk = doc.getSheets().getByName("Weekly")
        cur = wk.createCursor()
        cur.gotoEndOfUsedArea(False)
        ends = []
        for r in range(min(cur.getRangeAddress().EndRow + 1, 20)):
            for c in range(min(cur.getRangeAddress().EndColumn + 1, 20)):
                f = wk.getCellByPosition(c, r).getFormula()
                ends += [int(m) for m in _re.findall(r"\$?%s\.\$?[A-Z]+\$?\d+:\$?[A-Z]+\$(\d+)" % _re.escape(sheet_name), f)]
        return min(ends) if ends else lim
    except Exception:
        return lim


def is_estimate_style(prov_source):
    """Orange italic marks a value that was inherited or derived rather than read from a source (.claude/CLAUDE.md rule 8)."""
    return bool(prov_source) and prov_source.startswith(("inherited", "derived"))


# ------------------------------------------------------------------ UNO helpers
def _cell(sh, c, r):
    return sh.getCellByPosition(c, r)


def _is_formula(cell):
    return cell.getFormula().startswith("=")


def _header(sh, key):
    for r in range(40):
        if _cell(sh, 0, r).getString() == key:
            names, j = [], 0
            end = sh.createCursor()
            end.gotoEndOfUsedArea(False)
            last = end.getRangeAddress().EndColumn
            names = [_cell(sh, j, r).getString() or None for j in range(last + 1)]
            return r, names
    raise GardenError("sheet %s: header row starting with %r not found" % (sh.getName(), key))


def _set(cell, v, date=False, text=False):
    if v is None:
        return
    if text or isinstance(v, str) and not (date and ISO.match(v)):
        cell.setString(v if isinstance(v, str) else textio.fmt(v))
    elif date and isinstance(v, str):
        cell.setValue(serial(v))
    else:
        cell.setValue(float(v))


def _set_prop(doc, name, value):
    p = doc.getDocumentProperties().getUserDefinedProperties()
    if p.getPropertySetInfo().hasPropertyByName(name):
        p.setPropertyValue(name, value)
    else:
        p.addProperty(name, 0, value)


def _get_prop(doc, name):
    p = doc.getDocumentProperties().getUserDefinedProperties()
    return p.getPropertyValue(name) if p.getPropertySetInfo().hasPropertyByName(name) else None


def _del_prop(doc, name):
    p = doc.getDocumentProperties().getUserDefinedProperties()
    if p.getPropertySetInfo().hasPropertyByName(name):
        p.removeProperty(name)


def _runs(cols):
    """[3,4,5,9,10] -> [(3,5),(9,10)]"""
    out = []
    for c in sorted(cols):
        if out and c == out[-1][1] + 1:
            out[-1] = (out[-1][0], c)
        else:
            out.append((c, c))
    return out


def _copy_rows(sh, c0, c1, src_row, first, last):
    """Copy cells c0..c1 of src_row to rows first..last (formulas adjust), doubling the block each step."""
    if last < first:
        return
    addr = lambda r0, r1: sh.getCellRangeByPosition(c0, r0, c1, r1).getRangeAddress()
    sh.copyRange(_cell(sh, c0, first).getCellAddress(), addr(src_row, src_row))
    done = first
    while done < last:
        n = min(done - first + 1, last - done)
        sh.copyRange(_cell(sh, c0, done + 1).getCellAddress(), addr(first, first + n - 1))
        done += n


# ------------------------------------------------------------------ template
def make_template(office, src, dst, report):
    """Copy src to dst with every input cell cleared and the layout recorded in a document property."""
    view_cells = [(d["sheet"], d["cell"]) for d in imp_ods._sheet_inputs(read_ods(src, imp_ods.VIEW_SHEETS), [])]
    doc = office.load(src)
    try:
        S = doc.getSheets()
        layout = {}
        for t, (sname, key, _) in SHEET_TABLES.items():
            if not S.hasByName(sname):
                raise GardenError("%s has no sheet %r" % (src, sname))
            sh = S.getByName(sname)
            h, names = _header(sh, key)
            cols = schema.TABLES[t][1]
            missing = [c for c in cols if c not in names]
            if missing:
                raise GardenError("sheet %s lacks column(s) %s" % (sname, ", ".join(missing)))
            inputs = [names.index(c) for c in cols]
            last = h
            while _cell(sh, 0, last + 1).getString() != "":
                last += 1
            first = h + 1
            if last < first:
                raise GardenError("sheet %s has no data rows to take formulas from" % sname)
            fcols = [j for j in range(len(names)) if j not in inputs and _is_formula(_cell(sh, j, last))]
            # normalise the input cells' text colour/slant to the column's usual look (drops estimate markers,
            # which build sets again from provenance), then clear the values
            for j in inputs:
                looks = {}
                for r in range(first, last + 1):
                    c = _cell(sh, j, r)
                    k = (c.getPropertyValue("CharColor"), int(c.getPropertyValue("CharPosture").value == "ITALIC"))
                    if k[0] != ORANGE:
                        looks[k] = looks.get(k, 0) + 1
                rng = sh.getCellRangeByPosition(j, first, j, last)
                if looks:
                    color, ital = max(looks.items(), key=lambda x: x[1])[0]
                    rng.setPropertyValue("CharColor", color)
                    import uno
                    rng.setPropertyValue("CharPosture", uno.Enum("com.sun.star.awt.FontSlant", "ITALIC" if ital else "NONE"))
                rng.clearContents(CLEAR)
            layout[t] = {"sheet": sname, "header_row": h, "first": first, "last": last,
                         "inputs": {c: names.index(c) for c in cols}, "formula_cols": fcols,
                         "span": max(fcols + inputs)}
            report.append("%-14s rows %d-%d, %d input and %d per-row formula columns"
                          % (sname, first + 1, last + 1, len(inputs), len(fcols)))
        # Settings: every typed value in A:C (formulas stay)
        st = S.getByName("Settings")
        cur = st.createCursor()
        cur.gotoEndOfUsedArea(False)
        for r in range(cur.getRangeAddress().EndRow + 1):
            for j in range(3):
                c = _cell(st, j, r)
                if not _is_formula(c):
                    c.clearContents(CLEAR)
        # hand-entered start dates on the views
        for sname, ref in view_cells:
            S.getByName(sname).getCellRangeByName(ref).clearContents(CLEAR)
        layout["sheet_inputs"] = [{"sheet": s, "cell": c} for s, c in view_cells]
        # local data rows are written by build; the baseline is left empty so local_data.py capture treats the
        # first legacy build of a generated sheet as "no baseline yet" (garden sheet pull replaces capture)
        if S.hasByName("Local baseline"):
            S.getByName("Local baseline").getCellRangeByPosition(0, 0, 4, 60000).clearContents(CLEAR)
        # photos and per-variety charts are regenerated by the report build
        if S.hasByName("Plant images"):
            dp = S.getByName("Plant images").getDrawPage()
            while dp.getCount():
                dp.remove(dp.getByIndex(0))
        _del_prop(doc, PROP_BUILD)
        _set_prop(doc, PROP_TEMPLATE, json.dumps({"version": 1, "source": os.path.basename(src), "layout": layout},
                                                  sort_keys=True))
        os.makedirs(os.path.dirname(os.path.abspath(dst)) or ".", exist_ok=True)
        office.save(doc, dst)
    finally:
        doc.close(True)
    return layout


def _draft_highlight(doc, sh, lay, end, range_last):
    """Put the rule AND($status="new";N($bags)=0) -> GP_Draft first in every conditional format of the Plantings data
    rows, so it wins over the grey 'disabled row' rule; it lapses by itself once bags > 0 or the status changes.
    Formats whose ranges stop short of range_last (0-based) are stretched so rows added by build are covered."""
    import uno
    from .imp_ods import col_letter
    styles = doc.getStyleFamilies().getByName("CellStyles")
    if not styles.hasByName(DRAFT_STYLE):
        st = doc.createInstance("com.sun.star.style.CellStyle")
        styles.insertByName(DRAFT_STYLE, st)
        st.setPropertyValue("CellBackColor", DRAFT_COLOR)
    first = lay["first"]
    cond = 'AND($%s%d="new",N($%s%d)=0)' % (col_letter(lay["inputs"]["status"]), first + 1,
                                            col_letter(lay["inputs"]["bags_to_plant"]), first + 1)
    expr = uno.getConstantByName("com.sun.star.sheet.ConditionFormatOperator.EXPRESSION")
    ctype = uno.getConstantByName("com.sun.star.sheet.ConditionEntryType.CONDITION")
    cfs = sh.getPropertyValue("ConditionalFormats")
    for f in cfs.getConditionalFormats():
        addrs = f.getPropertyValue("Range").getRangeAddresses()
        if not any(a.StartRow <= first <= a.EndRow for a in addrs):
            continue
        names = []
        for k in range(f.getCount()):
            try:
                names.append(f.getByIndex(k).getPropertyValue("StyleName"))
            except Exception:
                names.append(None)
        if DRAFT_STYLE not in names:
            # createEntry appends whatever position is asked for: append, shift every rule down one, write slot 0
            f.createEntry(ctype, f.getCount())
            props = ("Operator", "Formula1", "Formula2", "StyleName")
            for k in range(f.getCount() - 1, 0, -1):
                src, dst = f.getByIndex(k - 1), f.getByIndex(k)
                for pn in props:
                    try:
                        dst.setPropertyValue(pn, src.getPropertyValue(pn))
                    except Exception:
                        pass
            e = f.getByIndex(0)
            e.setPropertyValue("Operator", expr)
            e.setPropertyValue("Formula1", cond)
            e.setPropertyValue("Formula2", "")
            e.setPropertyValue("StyleName", DRAFT_STYLE)
        short = [a for a in addrs if a.StartRow == first and a.EndRow < range_last]
        if short:
            rs = doc.createInstance("com.sun.star.sheet.SheetCellRanges")
            for a in addrs:
                if a in short:
                    a.EndRow = range_last
                rs.addRangeAddress(a, False)
            try:
                f.setPropertyValue("Range", rs)
            except Exception:
                pass


def Office_pv(name, value):
    import uno
    p = uno.createUnoStruct("com.sun.star.beans.PropertyValue")
    p.Name, p.Value = name, value
    return p


STATUS_HELP = ("new/planned/seeded/transplanted/direct-sown/harvesting/done (seeded = sown indoors; direct-sown = "
               "sown in the bag or bed; new = added by garden plant enable). Pick from the list; garden sheet pull reads it.")


def _status_list(doc, sh, lay, end):
    """Dropdown of the status values on the Plantings status column, and its line on the Columns tab."""
    import uno
    j = lay["inputs"]["status"]
    rng = sh.getCellRangeByPosition(j, lay["first"], j, end)
    v = rng.getPropertyValue("Validation")
    v.setPropertyValue("Type", uno.Enum("com.sun.star.sheet.ValidationType", "LIST"))
    v.setPropertyValue("ShowErrorMessage", False)
    v.setFormula1(";".join('"%s"' % s for s in schema.STATUS_ORDER))
    rng.setPropertyValue("Validation", v)
    S = doc.getSheets()
    if S.hasByName("Columns"):
        cs = S.getByName("Columns")
        for r in range(400):
            if cs.getCellByPosition(0, r).getString() == "status" and "tracker" in cs.getCellByPosition(2, r).getString():
                cs.getCellByPosition(2, r).setString(STATUS_HELP)
                break


# ------------------------------------------------------------------ build
def _table_rows(con, t):
    cols = textio.table_cols(t)
    order = ", ".join('"%s" IS NULL, "%s"' % (c, c) for c in textio.sort_cols(t))
    return [dict(zip(cols, r)) for r in
            con.execute("SELECT %s FROM %s ORDER BY %s" % (", ".join('"%s"' % c for c in cols), t, order))]


def _pair_check(sh, lay, last, range_last=None):
    """Rewrite pair_check (the formula the legacy workbook scripts used) on rows first..last; its ranges run to
    range_last (default last) so rows added later in the sheet are counted too."""
    ix = lambda n: lay["names"].index(n)
    from .imp_ods import col_letter
    B, E, J, P = (col_letter(ix(n)) for n in ("bags_to_plant", "row_type", "planting_id", "pair_check"))
    top, end = lay["first"] + 1, max(last, range_last or last) + 1
    for r in range(top, last + 2):
        oth = "(SUMIFS($%s$%d:$%s$%d;$%s$%d:$%s$%d;%s%d)-%s%d)" % (B, top, B, end, J, top, J, end, J, r, B, r)
        _cell(sh, ix("pair_check"), r - 1).setFormula(
            '=IF(COUNTIF($%s$%d:$%s$%d;%s%d)<2;"";IF(%s%d=%s;"ok";IF(%s%d<%s;"MISMATCH: raise this row to "&%s&" to match the "'
            '&IF(%s%d="start indoors";"starts row";"seed row");"MISMATCH: set the "&IF(%s%d="start indoors";"starts row";'
            '"seed row")&" to "&%s%d)))' % (J, top, J, end, J, r, B, r, oth, B, r, oth, oth, E, r, E, r, B, r))


def build(office, con, template, out, report, plan_texts=()):
    """Build the workbook `out` from the database. plan_texts: [(sheet, cell, template text, text for this plan)]
    (plantexts.filled_texts): cells that still hold the template text get this plan's (#32)."""
    props = user_props(template)
    if PROP_TEMPLATE not in props:
        raise GardenError("%s is not a garden template (run `garden sheet template WORKBOOK.ods`)" % template)
    meta = json.loads(props[PROP_TEMPLATE])["layout"]
    limits = range_limits(template)
    stamp = db_hash(con)
    prov = {}
    for t, k, c, p, s in con.execute('SELECT table_name, key, "column", provenance, source FROM provenance'):
        prov[(t, k, c)] = (p, s)
    tmp = out + ".building.ods"
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    shutil.copyfile(template, tmp)
    doc = office.load(tmp)
    import uno
    italic = uno.Enum("com.sun.star.awt.FontSlant", "ITALIC")
    try:
        S = doc.getSheets()
        measure = []
        for t, lay in meta.items():
            if t == "sheet_inputs":
                continue
            sh = S.getByName(lay["sheet"])
            rows = _table_rows(con, t)
            first, last, span = lay["first"], lay["last"], lay["span"]
            need = first + len(rows) - 1
            lim = limits.get(lay["sheet"])
            if lim is not None and need + 1 > lim:
                raise GardenError("%s: %d rows do not fit; formulas elsewhere read rows %d-%d only"
                                  % (lay["sheet"], len(rows), first + 1, lim))
            if need < last and t not in KEEP_ROWS:
                # fewer rows than the template: drop the surplus (keep at least the first row as the prototype);
                # copy the prototype's formulas up first so the kept rows carry the newest formula
                keep_to = max(need, first)
                for c0, c1 in _runs(lay["formula_cols"]):
                    _copy_rows(sh, c0, c1, last, keep_to, keep_to)
                sh.getRows().removeByIndex(keep_to + 1, last - keep_to)
                report.append("%s: %d row(s), %d template row(s) removed" % (lay["sheet"], len(rows), last - keep_to))
                last = keep_to
            end = max(last, need)
            if need > last:              # extend: copy the prototype row (formulas, formats) below
                _copy_rows(sh, 0, span, last, last + 1, need)
                report.append("%s: added %d formula row(s) below the template's %d" % (lay["sheet"], need - last, last - first + 1))
            # one formula per column: copy the prototype's formula cells to every row
            for c0, c1 in _runs(lay["formula_cols"]):
                if last > first:
                    _copy_rows(sh, c0, c1, last, first, last - 1)
            for j in lay["inputs"].values():
                sh.getCellRangeByPosition(j, first, j, end).clearContents(CLEAR)
            dates = set(SHEET_TABLES[t][2])
            text_only = t in TEXT_ONLY
            for i, d in enumerate(rows):
                r = first + i
                for c, j in lay["inputs"].items():
                    v = d.get(c)
                    cell = _cell(sh, j, r)
                    _set(cell, v, date=c in dates, text=text_only or (c in schema.TEXT_COLS and c not in dates))
                    if v is None:
                        continue
                    est = False
                    if t in ("varieties", "market_prices"):
                        p = prov.get((t, d["variety"], c))
                        est = bool(p) and p[0] == "estimated" and is_estimate_style(p[1])
                    elif t == "seed_costs" and c == "seed_count":
                        est = "seed_count ESTIMATED" in (d.get("notes") or "")
                    if est:
                        cell.setPropertyValue("CharColor", ORANGE)
                        cell.setPropertyValue("CharPosture", italic)
            measure.append((sh, first, end))
            if t == "plantings":
                lay = dict(lay, last=last, names=[_cell(sh, j, lay["header_row"]).getString() for j in range(span + 1)])
                plim = range_limits_doc(doc, lay["sheet"], limits)
                _pair_check(sh, lay, end, (plim - 1) if plim else end)
                _draft_highlight(doc, sh, lay, end, (plim - 1) if plim else end)
                _status_list(doc, sh, lay, end)
        # settings, by line; formula cells stay
        st = S.getByName("Settings")
        for line, a, b, c, fc in con.execute("SELECT line, a, b, c, formula_cols FROM settings ORDER BY line"):
            for j, (name, v) in enumerate(zip("abc", (a, b, c))):
                if name in (fc or "") or v is None:
                    continue
                cell = _cell(st, j, line - 1)
                if _is_formula(cell):
                    report.append("WARNING: Settings %s%d is a formula in the template; value %r not written"
                                  % ("ABC"[j], line, v))
                    continue
                _set(cell, v, date=j > 0)
        for sname, ref, v in con.execute("SELECT sheet, cell, value FROM sheet_inputs ORDER BY sheet, cell"):
            _set(S.getByName(sname).getCellRangeByName(ref), v, date=True)
        write_plan_texts(S, plan_texts, report)
        _set_prop(doc, PROP_BUILD, stamp)
        doc.calculateAll()
        # LibreOffice does not re-measure auto row heights when values are set through the API; measure after the
        # recalculation so formula results count
        for sh, a, b in measure:
            sh.getCellRangeByPosition(0, a, 0, b).getRows().setPropertyValue("OptimalHeight", True)
        office.save(doc, tmp)
    finally:
        doc.close(True)
    os.replace(tmp, out)
    return stamp


def write_plan_texts(sheets, plan_texts, report):
    """Put this plan's year, zone, dates and weeks into the texts that describe it (#32). A cell whose text is no
    longer the template's is left as it is and reported."""
    for sheet_name, ref, template_text, plan_text in plan_texts:
        if not sheets.hasByName(sheet_name):
            continue
        cell = sheets.getByName(sheet_name).getCellRangeByName(ref)
        current = cell.getString()
        if current == plan_text:
            continue
        if current != template_text:
            report.append("WARNING: %s %s does not hold the template's text; not changed to %r"
                          % (sheet_name, ref, plan_text[:60]))
            continue
        cell.setString(plan_text)


# ------------------------------------------------------------------ pull (no UNO)
def _sheet_table(sheets, t):
    sname, key, _ = SHEET_TABLES[t]
    rows = sheets.get(sname)
    if rows is None:
        raise GardenError("workbook has no sheet %r" % sname)
    return imp_ods._table(rows, key, schema.TABLES[t][1], [], sname)


def _norm(t, c, v):
    return textio.normalise(c, imp_ods._s(v))


def in_row_order(rows):
    """Rows sorted for comparing two tables as sets (#329). A blank (None), a number and a text in the same column
    can't be compared in Python, so each value sorts by its kind first (blank, number, text), then by itself."""
    return sorted(rows, key=lambda row: tuple(sortable_value(value) for value in row))


def sortable_value(value):
    if value is None:
        return (0, 0)
    if isinstance(value, (int, float)):
        return (1, value)
    return (2, str(value))


def diff_sheet(con, path):
    """Edits in the workbook that are not in the database: [(kind, table, key, column, db value, sheet value)].
    kind: change (pullable) | info (reported only)."""
    sheets = read_ods(path, ["Plantings", "Varieties", "Market Prices", "Settings", "Seed vendors", "Seed costs",
                             "Local data"] + imp_ods.VIEW_SHEETS)
    out = []
    # plantings: editable columns by planting key
    cols = textio.table_cols("plantings")
    db = {tuple(r[cols.index(k)] for k in schema.PLANTING_KEY): dict(zip(cols, r))
          for r in con.execute("SELECT %s FROM plantings" % ", ".join('"%s"' % c for c in cols))}
    seen = set()
    for d in _sheet_table(sheets, "plantings"):
        key = tuple(_norm("plantings", k, d.get(k)) for k in schema.PLANTING_KEY)
        seen.add(key)
        if key not in db:
            out.append(("info", "plantings", "|".join(textio.fmt(x) for x in key), None, None,
                        "row is in the sheet but not in the database (not pulled; `garden plant enable` adds rows)"))
            continue
        for c in PULL_PLANTING_COLS:
            a, b = db[key].get(c), _norm("plantings", c, d.get(c))
            if c == "status" and isinstance(b, str) and b.strip().lower() in schema.LEGACY_STATUS:
                b = schema.status_from_legacy(b.strip().lower(), key[2])
            if a != b:
                out.append(("change", "plantings", key, c, a, b))
    for key in db:
        if key not in seen:
            out.append(("info", "plantings", "|".join(textio.fmt(x) for x in key), None, None,
                        "row is in the database but not in the sheet (not removed; `garden plant cleanup` removes rows)"))
    # crop values: every input column, by variety
    for t in ("varieties", "market_prices"):
        cols = schema.TABLES[t][1]
        db = {r[0]: dict(zip(cols, r)) for r in con.execute("SELECT %s FROM %s" % (", ".join('"%s"' % c for c in cols), t))}
        for d in _sheet_table(sheets, t):
            k = d.get("variety")
            if k not in db:
                out.append(("info", t, k, None, None, "new row in the sheet, not pulled"))
                continue
            for c in cols[1:]:
                a, b = db[k].get(c), _norm(t, c, d.get(c))
                if a != b:
                    out.append(("change", t, k, c, a, b))
    # settings: typed cells by line
    db = {r[0]: r[1:] for r in con.execute("SELECT line, a, b, c, formula_cols FROM settings")}
    for d in imp_ods._settings(sheets["Settings"], []):
        line = d["line"]
        old = db.get(line)
        if old is None:
            out.append(("info", "settings", line, None, None, "new line in the sheet, not pulled: %r" % d["a"]))
            continue
        for j, c in enumerate("abc"):
            a, b = old[j], textio.normalise(c, d[c])
            if a != b and c not in (old[3] or ""):
                out.append(("change", "settings", line, c, a, b))
    db = {(r[0], r[1]): r[2] for r in con.execute("SELECT sheet, cell, value FROM sheet_inputs")}
    for (sname, ref), a in sorted(db.items()):
        rows = sheets.get(sname) or []
        m = re.match(r"^([A-Z]+)(\d+)$", ref)
        cidx = sum((ord(ch) - 64) * 26 ** i for i, ch in enumerate(reversed(m.group(1)))) - 1
        ridx = int(m.group(2)) - 1
        v = rows[ridx][cidx] if ridx < len(rows) and cidx < len(rows[ridx]) else (None, False)
        b = textio.normalise("value", imp_ods._s(v[0]))
        if a != b and not v[1]:
            out.append(("change", "sheet_inputs", (sname, ref), "value", a, b))
    # seeds and local data are maintained by `garden seed` / local_data.py: report, do not pull
    for t in ("seed_vendors", "seed_costs", "local_data"):
        cols = textio.table_cols(t)
        dbrows = in_row_order(tuple(r) for r in con.execute("SELECT %s FROM %s" % (", ".join('"%s"' % c for c in schema.TABLES[t][1]), t)))
        sh = in_row_order(tuple(_norm(t, c, d.get(c)) for c in schema.TABLES[t][1]) for d in _sheet_table(sheets, t))

        # the status column is written by local_data.py apply, not data
        if t == "local_data":
            i = schema.LOCAL_COLS.index("status")
            dbrows = in_row_order(r[:i] + r[i + 1:] for r in dbrows)
            sh = in_row_order(r[:i] + r[i + 1:] for r in sh)
        if dbrows != sh:
            out.append(("info", t, None, None, None,
                        "%s differs from the database (%d rows in sheet, %d in database); not pulled"
                        % (SHEET_TABLES[t][0], len(sh), len(dbrows))))
    return out


def apply_changes(con, changes, today=None):
    today = (today or dt.date.today()).isoformat()
    for kind, t, key, c, a, b in changes:
        if kind != "change":
            continue
        if t == "plantings":
            where = " AND ".join('"%s" = ?' % k for k in schema.PLANTING_KEY)
            con.execute('UPDATE plantings SET "%s" = ? WHERE %s' % (c, where), (b,) + tuple(key))
        elif t in ("varieties", "market_prices"):
            con.execute('UPDATE %s SET "%s" = ? WHERE variety = ?' % (t, c), (b, key))
            if b is None:
                con.execute('DELETE FROM provenance WHERE table_name = ? AND key = ? AND "column" = ?', (t, key, c))
            else:
                con.execute("INSERT OR REPLACE INTO provenance VALUES (?, ?, ?, 'user', ?)",
                            (t, key, c, "edited in the workbook %s (add the source)" % today))
        elif t == "settings":
            con.execute('UPDATE settings SET "%s" = ? WHERE line = ?' % c, (b, key))
        elif t == "sheet_inputs":
            con.execute("UPDATE sheet_inputs SET value = ? WHERE sheet = ? AND cell = ?", (b,) + tuple(key))


# ------------------------------------------------------------------ the sheet endpoints (#52)
# `garden sheet build`, `pull` and `status` as functions: they return what they found or did and raise GardenError;
# the command modules print the changes and decide on --force.
def edits_not_pulled(con, path):
    """{"exists", "made_by_garden", "changes": [edits in the workbook that are not in the database]}."""
    if not os.path.exists(path):
        return {"exists": False, "made_by_garden": False, "changes": []}
    made_by_garden = PROP_BUILD in user_props(path)
    changes = [change for change in diff_sheet(con, path) if change[0] == "change"] if made_by_garden else []
    return {"exists": True, "made_by_garden": made_by_garden, "changes": changes}


def build_workbook(con, root, template, destination, office=None, build_options=None, writer="odf"):
    """Build the workbook at destination (backing up the one there). Returns {"path", "stamp", "report", "backup",
    "writer"}. The caller checks edits_not_pulled first. writer: "odf" (default) writes the file directly, without
    LibreOffice (#13); "uno" builds it through LibreOffice, for one more release: office is then an open
    uno_session.Office, or one is started. build_options: extra keyword arguments for the build."""
    if not os.path.exists(template):
        raise GardenError("No template at %s. Make one: `garden sheet template WORKBOOK.ods`." % template)
    backup = db.backup(destination, root, "before-build") if os.path.exists(destination) else None
    report = []

    from . import plantexts
    options = dict(build_options or {})
    options.setdefault("plan_texts", plantexts.filled_texts(con, root))    # this plan's year, zone and place (#32)

    if writer == "odf":
        from . import odswrite
        stamp = odswrite.build_workbook_odf(con, template, destination, report, **options)
    elif office is None:
        from .uno_session import Office
        with Office() as office:
            stamp = build(office, con, template, destination, report, **options)
    else:
        stamp = build(office, con, template, destination, report, **options)
    return {"path": destination, "stamp": stamp, "report": report, "backup": backup, "writer": writer}


def pull_status(con, path):
    """{"stamp", "changes", "database_moved"}: the workbook's edits and whether the database changed after the
    build (then a pull would overwrite those database changes)."""
    if not os.path.exists(path):
        raise GardenError("No workbook at %s. Run `garden sheet build`." % path)
    stamp = user_props(path).get(PROP_BUILD)
    if stamp is None:
        raise GardenError("%s was not made by `garden sheet build` (no build stamp); import it with "
                          "`garden data import-ods` instead." % path)
    now = db_hash(con)
    synced = dict(con.execute("SELECT key, value FROM meta").fetchall()).get("sheet_synced:" + stamp)
    return {"stamp": stamp, "changes": diff_sheet(con, path), "database_moved": now not in (stamp, synced)}


def pull_edits(con, root, status, force=False):
    """Apply the workbook's edits (pull_status) to the database. Returns {"pulled", "backup"}."""
    pulled = sum(1 for change in status["changes"] if change[0] == "change")
    if not pulled:
        return {"pulled": 0, "backup": None}
    if status["database_moved"] and not force:
        raise GardenError("Refusing to pull: rebuild the sheet (`garden sheet build`) and redo the edits, or pull "
                          "with --force (sheet values win for the cells listed above).")
    backup = db.backup(db.db_path(root), root, "before-pull")
    with con:
        apply_changes(con, status["changes"])
        con.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", ("sheet_synced:" + status["stamp"], db_hash(con)))
    return {"pulled": pulled, "backup": backup}
