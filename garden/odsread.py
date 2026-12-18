"""Minimal ODS reader (stdlib only): values AND whether a cell holds a formula."""
import os
import zipfile
import xml.etree.ElementTree as ET

NS = {
    "t": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "o": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "x": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}
T = "{%s}" % NS["t"]
O = "{%s}" % NS["o"]
X = "{%s}" % NS["x"]


def _cell_value(c):
    vt = c.get(O + "value-type")
    if vt is None:
        return None
    if vt in ("float", "percentage", "currency"):
        v = float(c.get(O + "value"))
        return int(v) if v == int(v) and abs(v) < 1e15 else v
    if vt == "date":
        return c.get(O + "date-value")
    if vt == "boolean":
        return c.get(O + "boolean-value") == "true"
    if vt == "string":
        sv = c.get(O + "string-value")
        if sv is not None:
            return sv
        paras = []
        for p in c.findall(X + "p"):
            paras.append("".join(p.itertext()))
        return "\n".join(paras)
    return "".join(c.itertext())


def read_ods(path, sheets=None, maxcols=200):
    """Return {sheet: [[(value, is_formula), ...], ...]} with trailing empties trimmed."""
    out = {}
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, FileNotFoundError, IsADirectoryError) as problem:
        from .db import GardenError
        reason = "no such file" if isinstance(problem, FileNotFoundError) else \
            "it isn't a workbook (.ods): the file may be damaged, or not a workbook"
        raise GardenError("Unable to open: %s\n%s." % (os.path.abspath(path), reason[0].upper() + reason[1:]))
    with archive as z:
        root = ET.fromstring(z.read("content.xml"))
    for tab in root.iter(T + "table"):
        name = tab.get(T + "name")
        if sheets and name not in sheets:
            continue
        rows = []
        for row in tab.iter(T + "table-row"):
            rrep = int(row.get(T + "number-rows-repeated", "1"))
            cells = []
            for c in row:
                if c.tag not in (T + "table-cell", T + "covered-table-cell"):
                    continue
                crep = int(c.get(T + "number-columns-repeated", "1"))
                val = _cell_value(c)
                isf = c.get(T + "formula") is not None
                if crep > 50 and val is None:
                    crep = 1  # trailing blank run
                cells.extend([(val, isf)] * min(crep, maxcols - len(cells)) if len(cells) < maxcols else [])
            while cells and cells[-1][0] is None and not cells[-1][1]:
                cells.pop()
            if rrep > 50 and not cells:
                rrep = 1
            for _ in range(min(rrep, 2000)):
                rows.append(cells)
        while rows and not rows[-1]:
            rows.pop()
        out[name] = rows
    return out
