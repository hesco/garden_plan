"""Deterministic CSV text for the database tables."""
import csv, hashlib, json, os, re
from .schema import TABLES, TEXT_COLS, SCHEMA_VERSION

_NUM = re.compile(r"^-?(0|[1-9]\d*)(\.\d+)?$")


def fmt(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        s = format(v, ".15g")
        return s
    return str(v)


def coerce(col, s):
    if s is None or s == "":
        return None
    if col in TEXT_COLS:
        return s
    if _NUM.match(s):
        return float(s) if "." in s else int(s)
    return s


def table_cols(name):
    _, cols, _, has_ord = TABLES[name]
    return (["ord"] if has_ord else []) + cols


def sort_key(name):
    _, cols, pk, has_ord = TABLES[name]
    if has_ord:
        return ["ord"]
    return pk or cols


def dump_table(con, name, root):
    path = os.path.join(root, TABLES[name][0])
    cols = table_cols(name)
    order = ", ".join('"%s" IS NULL, "%s"' % (c, c) for c in sort_key(name))
    rows = con.execute('SELECT %s FROM %s ORDER BY %s' % (", ".join('"%s"' % c for c in cols), name, order)).fetchall()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = _render(cols, rows)
    return path, text, len(rows)


def _render(cols, rows):
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in rows:
        w.writerow([fmt(v) for v in r])
    return buf.getvalue()


def manifest_text(counts):
    return json.dumps({"schema_version": SCHEMA_VERSION, "tables": counts}, indent=2, sort_keys=True) + "\n"


def read_table(name, root):
    path = os.path.join(root, TABLES[name][0])
    if not os.path.exists(path):
        return None
    with open(path, newline="", encoding="utf-8") as f:
        rd = csv.reader(f)
        header = next(rd, None)
        rows = [[coerce(h, v) for h, v in zip(header, r)] for r in rd]
    return header, rows
