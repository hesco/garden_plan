import os, shutil, sqlite3, time
from . import schema, textio


_OPEN = []          # connections opened by the current command; cli.main closes them


def close_all():
    while _OPEN:
        try:
            _OPEN.pop().close()
        except Exception:
            pass


class GardenError(Exception):
    """An error reported to the user as one line, exit code 1."""


def data_dir(arg=None):
    """The data folder: --data-dir, $GARDEN_HOME, the nearest garden.toml, ./data, the default garden (garden.paths)."""
    from . import paths
    return paths.resolve(arg)[0]


def db_path(root):
    return os.path.join(root, "local", "garden.sqlite")


def backup(path, root, tag):
    if not os.path.exists(path):
        return None
    d = os.path.join(root, "local", "backup")
    os.makedirs(d, exist_ok=True)
    base = os.path.join(d, "%s.%s.%s" % (os.path.basename(path), time.strftime("%Y%m%d-%H%M%S"), tag))
    dst, n = base, 1
    while os.path.exists(dst):
        n += 1
        dst = "%s.%d" % (base, n)
    shutil.copy2(path, dst)
    return dst


def user_version(con):
    return con.execute("PRAGMA user_version").fetchone()[0]


def connect(root, readonly=False, check_version=True):
    p = db_path(root)
    if not os.path.exists(p):
        raise GardenError("No database at %s. Run `garden data load` or `garden data import-ods FILE`." % p)
    con = sqlite3.connect("file:%s?mode=ro" % p, uri=True) if readonly else sqlite3.connect(p)
    _OPEN.append(con)
    if check_version:
        v = user_version(con)
        if v < schema.SCHEMA_VERSION:
            raise GardenError("Database schema is v%d, this garden needs v%d. Run `garden data migrate`."
                              % (v, schema.SCHEMA_VERSION))
        if v > schema.SCHEMA_VERSION:
            raise GardenError("Database schema v%d is newer than this garden (v%d). Upgrade garden."
                              % (v, schema.SCHEMA_VERSION))
    return con


def create_fresh(con):
    con.executescript(schema.ddl())
    con.execute("PRAGMA user_version = %d" % schema.SCHEMA_VERSION)


def new_db_file(root):
    """Create an empty current-schema database in a temp file next to the real one; returns (con, tmp path)."""
    p = db_path(root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".new"
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    create_fresh(con)
    return con, tmp


def install_db_file(con, tmp, root):
    con.commit()
    con.close()
    os.replace(tmp, db_path(root))


def insert(con, name, rows, cols=None, mode="insert"):
    """mode: insert (fail on duplicate key) | replace (upsert by primary key) | ignore."""
    cols = cols or textio.table_cols(name)
    verb = {"insert": "INSERT", "replace": "INSERT OR REPLACE", "ignore": "INSERT OR IGNORE"}[mode]
    sql = "%s INTO %s (%s) VALUES (%s)" % (verb, name, ", ".join('"%s"' % c for c in cols), ", ".join("?" * len(cols)))
    con.executemany(sql, rows)


def counts(con):
    return {t: con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0] for t in schema.TABLES}


def table_rows(con, name):
    cols = textio.table_cols(name)
    return sorted(con.execute("SELECT %s FROM %s" % (", ".join('"%s"' % c for c in cols), name)).fetchall(),
                  key=lambda r: [(v is None, type(v).__name__, v if v is not None else 0) for v in r])
