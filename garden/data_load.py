"""`garden data load`: rebuild garden.sqlite from the text."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'data', 'load', 'rebuild garden.sqlite from the text'


def add_arguments(p):
    g = p.add_mutually_exclusive_group()
    g.add_argument("--replace", action="store_true", help="rebuild from scratch (default)")
    g.add_argument("--merge", action="store_true", help="upsert the text into the existing database; text wins")


def read_text(root, out):
    """{table: (cols, rows)} from the text dump, validated against the current schema."""
    man = textio.read_manifest(root)
    if man and man.get("schema_version", 0) > schema.SCHEMA_VERSION:
        raise GardenError("Text in %s was written by schema v%s; this garden knows v%d. Upgrade garden."
                          % (root, man.get("schema_version"), schema.SCHEMA_VERSION))
    data, found = {}, 0
    for name in schema.TABLES:
        r = textio.read_table(name, root)
        if r is None:
            out.detail("  (no %s; table %s left empty)" % (schema.TABLES[name][0], name))
            data[name] = (textio.table_cols(name), [])
            continue
        found += 1
        header, rows = r
        known = textio.table_cols(name)
        unknown = [h for h in header if h not in known]
        if unknown:
            raise GardenError("%s: unknown column(s) %s" % (textio.table_path(name, root), ", ".join(unknown)))
        dup = imp_ods.duplicate_keys(name, [tuple(row[header.index(c)] if c in header else None for c in known)
                                            for row in rows])
        if dup:
            raise GardenError("%s: duplicate key(s): %s" % (textio.table_path(name, root), "; ".join(dup[:10])))
        if "ord" in known and "ord" not in header:     # text from before the table had "ord": keep file order
            header = ["ord"] + header
            rows = [[10 * (i + 1)] + r for i, r in enumerate(rows)]
        data[name] = (header, rows)
    if not found:
        raise GardenError("No text dump found under %s (expected e.g. %s)." % (root, schema.TABLES["varieties"][0]))
    if man:
        for name, n in man.get("tables", {}).items():
            if name in data and len(data[name][1]) != n:
                out.err("WARNING: manifest says %s has %d rows, text has %d" % (name, n, len(data[name][1])))
    return data


def run(a, out):
    root = db.data_dir(a.data_dir)
    data = read_text(root, out)
    p = db.db_path(root)
    exists = os.path.exists(p)
    mode = "merge" if a.merge else "replace"
    if a.merge and not exists:
        raise GardenError("--merge needs an existing database at %s" % p)
    out.info("Text in %s:" % root)
    counts_table({t: len(v[1]) for t, v in data.items()}, out)
    if exists and mode == "replace":
        try:
            con = db.connect(root, readonly=True, check_version=False)
            stale = textio.stale_files(con, root)
            con.close()
        except sqlite3.Error as e:
            stale = ["(database unreadable: %s)" % e]
        if not stale:
            out.info("Database already matches the text.")
            return NOTHING
        if a.dry_run:
            out.info("Dry run: would rebuild %s from text (it differs in: %s)." % (p, ", ".join(stale)))
            return OK
        out.info("The database has changes that are not in the text dump (%s). Rebuilding discards them;"
                 " run `garden data dump` first to keep them." % ", ".join(stale))
        if not confirm(a, out, "Rebuild %s from text" % p):
            return ERROR
    elif a.dry_run:
        out.info("Dry run: would %s %s." % ("merge the text into" if a.merge else "create", p))
        return OK
    if exists:
        out.info("backup: %s" % db.backup(p, root, "before-load"))
    if mode == "replace":
        con, tmp = db.new_db_file(root)
        try:
            for name, (cols, rows) in data.items():
                db.insert(con, name, rows, cols)
        except Exception:
            con.close()
            os.remove(tmp)
            raise
        db.install_db_file(con, tmp, root)
    else:
        con = db.connect(root)
        with con:
            for name, (cols, rows) in data.items():
                if schema.TABLES[name][2]:
                    db.insert(con, name, rows, cols, mode="replace")
                else:   # no primary key: add rows that are not already there
                    have = set(con.execute("SELECT %s FROM %s" % (", ".join('"%s"' % c for c in cols), name)).fetchall())
                    db.insert(con, name, [r for r in rows if tuple(r) not in have], cols)
        con.close()
    con = db.connect(root, readonly=True)
    out.info("Loaded (%s) into %s:" % (mode, p))
    counts_table(db.counts(con), out)
    con.close()
    return OK
