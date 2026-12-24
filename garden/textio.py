"""Deterministic CSV text for the database tables.

Invariant: for every value v that can be in the database, coerce(col, fmt(v)) == v (up to None/"" and
bool -> "true"/"false", which import already normalises). Numbers are written in Python's shortest
round-trip form and text is only read back as a number when it is written in exactly that form,
so dump -> load -> dump is byte-identical."""
import csv, io, json, math, os
from .schema import TABLES, TEXT_COLS, SCHEMA_VERSION, MANIFEST


def whole_if_whole(number):
    """7.0 as 7: a count that is whole is stored and shown as a whole number, whatever sent it (bags from a form or the
    API arrive as floats; #554; @hesco, in chat, 2026-12-24 15:01). A fraction, or a value that isn't a number,
    is left as it is."""
    if isinstance(number, float) and number.is_integer():
        return int(number)
    return number


def fmt(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return repr(v)              # shortest round-trip form; 2.0 stays "2.0" so it reads back as a float
    return str(v)


def _num(s):
    try:
        v = int(s)
    except ValueError:
        try:
            v = float(s)
        except ValueError:
            return None
        if math.isnan(v) or math.isinf(v):
            return None
    return v if fmt(v) == s else None


def coerce(col, s):
    if s is None or s == "":
        return None
    if col in TEXT_COLS:
        return s
    v = _num(s)
    return s if v is None else v


def normalise(col, v):
    """The value as it will be stored, so imported rows equal rows loaded back from text."""
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        v = fmt(v)
    if col in TEXT_COLS:
        return v if isinstance(v, str) else fmt(v)
    if isinstance(v, str):
        return coerce(col, v)
    return v


def table_cols(name):
    _, cols, _, has_ord = TABLES[name]
    return (["ord"] if has_ord else []) + cols


def sort_cols(name):
    _, cols, pk, has_ord = TABLES[name]
    if has_ord:
        return ["ord"] + (pk or cols)
    return (pk or []) + [c for c in cols if c not in (pk or [])]


def table_path(name, root):
    return os.path.join(root, TABLES[name][0])


def render_table(con, name):
    cols = table_cols(name)
    order = ", ".join('"%s" IS NULL, "%s"' % (c, c) for c in sort_cols(name))
    rows = con.execute("SELECT %s FROM %s ORDER BY %s" % (", ".join('"%s"' % c for c in cols), name, order)).fetchall()
    return render(cols, rows), len(rows)


def render(cols, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in rows:
        w.writerow([fmt(v) for v in r])
    return buf.getvalue()


def is_shared(name):
    """Shared reference data is committed; tables under local/ are one gardener's own plan."""
    return not TABLES[name][0].startswith("local/")


def manifest_text(counts):
    """Schema version and row counts of the shared (committed) tables only, so the committed
    manifest does not change when your own plan does."""
    shared = {t: n for t, n in counts.items() if is_shared(t)}
    return json.dumps({"schema_version": SCHEMA_VERSION, "tables": shared}, indent=2, sort_keys=True) + "\n"


def render_all(con):
    """{path relative to data dir: text} for every table plus the manifest."""
    out, counts = {}, {}
    for name in TABLES:
        text, n = render_table(con, name)
        out[TABLES[name][0]] = text
        counts[name] = n
    out[MANIFEST] = manifest_text(counts)
    return out


def read_manifest(root):
    p = os.path.join(root, MANIFEST)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def read_table(name, root):
    """(header, rows) with values coerced, or None if the file does not exist."""
    path = table_path(name, root)
    if not os.path.exists(path):
        return None
    with open(path, newline="", encoding="utf-8") as f:
        rd = csv.reader(f)
        header = next(rd, None) or []
        rows = []
        for n, r in enumerate(rd, start=2):
            if len(r) != len(header):
                raise ValueError("%s line %d: %d fields, header has %d" % (path, n, len(r), len(header)))
            rows.append([coerce(h, v) for h, v in zip(header, r)])
    return header, rows


def write_if_changed(path, text):
    old = None
    if os.path.exists(path):
        with open(path, encoding="utf-8", newline="") as f:
            old = f.read()
    if old == text:
        return False
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)
    return True


def stale_files(con, root):
    """Paths (relative) whose text on disk differs from the database."""
    out = []
    for rel, text in render_all(con).items():
        p = os.path.join(root, rel)
        cur = None
        if os.path.exists(p):
            with open(p, encoding="utf-8", newline="") as f:
                cur = f.read()
        if cur != text:
            out.append(rel)
    return out
