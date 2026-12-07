"""`garden data sql`: read-only SQL on garden.sqlite, CSV output.

Also a few sqlite3 shell dot-commands, so you need no sqlite3 program:
  .tables            the tables
  .schema [TABLE]    CREATE statements (all, or one table)
  .indexes [TABLE]   indexes
  .help              this list
Anything that writes is refused (the database is opened read-only)."""
import csv, sqlite3, sys
from . import textio, db
from .db import GardenError
from .cli import OK

TARGET, NAME, HELP = "data", "sql", "read-only SQL query (or .tables / .schema), CSV output"
DOT_HELP = ".tables | .schema [TABLE] | .indexes [TABLE] | .help"


def add_arguments(p):
    p.add_argument("query", metavar="SQL", help="a SELECT ... statement, or " + DOT_HELP)


def dot(con, command):
    """Lines of output for a sqlite3-style dot-command."""
    parts = command.split()
    cmd, arg = parts[0].lower(), (parts[1] if len(parts) > 1 else None)
    if cmd == ".help":
        return [DOT_HELP]
    if cmd == ".tables":
        return [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view') "
                                          "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    if cmd in (".schema", ".indexes", ".indices"):
        kind = "index" if cmd != ".schema" else None
        sql = "SELECT %s FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%%'" % (
            "name" if kind else "sql || ';'")
        args = []
        if kind:
            sql += " AND type = 'index'"
        if arg:
            sql += " AND tbl_name = ?"
            args.append(arg)
        rows = [r[0] for r in con.execute(sql + " ORDER BY tbl_name, type DESC, name", args)]
        if arg and not rows and not kind:
            raise GardenError("no table %r (see .tables)" % arg)
        return rows
    raise GardenError("unknown dot-command %s; supported: %s" % (parts[0], DOT_HELP))


def run(a, out):
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=True)
    con.execute("PRAGMA query_only = ON")
    q = a.query.strip()
    if q.startswith("."):
        for line in dot(con, q):
            print(line)
        return OK
    try:
        cur = con.execute(q)
    except sqlite3.Error as e:
        raise GardenError("SQL error: %s" % e)
    w = csv.writer(sys.stdout, lineterminator="\n")
    if cur.description:
        w.writerow([d[0] for d in cur.description])
        for r in cur:
            w.writerow([textio.fmt(v) for v in r])
    return OK
