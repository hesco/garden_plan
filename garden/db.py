import os, shutil, sqlite3, time
from . import schema, textio


def data_dir(arg=None):
    return os.path.abspath(arg or os.environ.get("GARDEN_HOME") or "data")


def db_path(root):
    return os.path.join(root, "local", "garden.sqlite")


def backup(path, root, tag):
    if not os.path.exists(path):
        return None
    d = os.path.join(root, "local", "backup")
    os.makedirs(d, exist_ok=True)
    dst = os.path.join(d, "%s.%s.%s" % (os.path.basename(path), time.strftime("%Y%m%d-%H%M%S"), tag))
    shutil.copy2(path, dst)
    return dst


def connect(root, create=False, readonly=False):
    p = db_path(root)
    if readonly:
        return sqlite3.connect("file:%s?mode=ro" % p, uri=True)
    if not os.path.exists(p) and not create:
        raise SystemExit("No database at %s. Run `garden data load` or `garden data import-ods FILE`." % p)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return sqlite3.connect(p)


def user_version(con):
    return con.execute("PRAGMA user_version").fetchone()[0]


def create_fresh(con):
    con.executescript(schema.ddl())
    con.execute("PRAGMA user_version = %d" % schema.SCHEMA_VERSION)


def insert(con, name, rows, replace=False):
    cols = textio.table_cols(name)
    verb = "INSERT OR REPLACE" if replace else "INSERT"
    con.executemany("%s INTO %s (%s) VALUES (%s)" % (verb, name, ", ".join('"%s"' % c for c in cols),
                    ", ".join("?" * len(cols))), rows)


def counts(con):
    return {t: con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0] for t in schema.TABLES}
