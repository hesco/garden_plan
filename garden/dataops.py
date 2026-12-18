"""The `garden data` operations as functions (#52): load, import a workbook, dump, migrate, query.

Each takes the data folder (or a connection), returns what it did, and raises GardenError. No printing and no
prompts: the `garden data ...` command modules ask (cli.confirm) and print; a GUI (#25) asks its own way.
"""
import os
import sqlite3

from . import db, imp_ods, paths, schema, textio
from .db import GardenError


# ----------------------------------------------------------------------------------------------- load
def read_text(root):
    """({table: (columns, rows)}, [warnings]) from the text dump, checked against this garden's schema: unknown
    columns and duplicate keys are errors; a row count that differs from the manifest is a warning."""
    manifest = textio.read_manifest(root)
    if manifest and manifest.get("schema_version", 0) > schema.SCHEMA_VERSION:
        raise GardenError("Text in %s was written by schema v%s; this garden knows v%d. Upgrade garden."
                          % (root, manifest.get("schema_version"), schema.SCHEMA_VERSION))
    data = {}
    warnings = []
    found = 0
    for name in schema.TABLES:
        table = textio.read_table(name, root)
        if table is None:
            warnings.append("(no %s; table %s left empty)" % (schema.TABLES[name][0], name))
            data[name] = (textio.table_cols(name), [])
            continue
        found += 1
        data[name] = checked_table(name, root, *table)
    if not found:
        raise GardenError("No text dump found under %s (expected e.g. %s)." % (root, schema.TABLES["varieties"][0]))
    if manifest:
        for name, count in manifest.get("tables", {}).items():
            if name in data and len(data[name][1]) != count:
                warnings.append("WARNING: manifest says %s has %d rows, text has %d" % (name, count, len(data[name][1])))
    return data, warnings


def checked_table(name, root, header, rows):
    known = textio.table_cols(name)
    unknown = [column for column in header if column not in known]
    if unknown:
        raise GardenError("%s: unknown column(s) %s" % (textio.table_path(name, root), ", ".join(unknown)))
    keys = [tuple(row[header.index(column)] if column in header else None for column in known) for row in rows]
    duplicates = imp_ods.duplicate_keys(name, keys)
    if duplicates:
        raise GardenError("%s: duplicate key(s): %s" % (textio.table_path(name, root), "; ".join(duplicates[:10])))
    if "ord" in known and "ord" not in header:          # text from before the table had "ord": keep file order
        header = ["ord"] + header
        rows = [[10 * (index + 1)] + row for index, row in enumerate(rows)]
    return header, rows


def unsaved_changes(root):
    """The text files the database differs from ([] when they match, None when there is no database): what a
    rebuild from text would discard."""
    path = db.db_path(root)
    if not os.path.exists(path):
        return None
    try:
        connection = db.connect(root, readonly=True, check_version=False)
        try:
            return textio.stale_files(connection, root)
        finally:
            connection.close()
    except sqlite3.Error as error:
        return ["(database unreadable: %s)" % error]


def load_text(root, data, merge=False):
    """Put the text (read_text) into the database: rebuilt from scratch, or merged (text wins). Backs up an existing
    database first. Returns {"mode", "path", "backup", "counts"}."""
    path = db.db_path(root)
    exists = os.path.exists(path)
    if merge and not exists:
        raise GardenError("--merge needs an existing database at %s" % path)
    backup = db.backup(path, root, "before-load") if exists else None

    if merge:
        merge_tables(root, data)
    else:
        replace_tables(root, data)

    connection = db.connect(root, readonly=True)
    try:
        counts = db.counts(connection)
    finally:
        connection.close()
    return {"mode": "merge" if merge else "replace", "path": path, "backup": backup, "counts": counts}


def replace_tables(root, data):
    connection, temporary = db.new_db_file(root)
    try:
        for name, (columns, rows) in data.items():
            db.insert(connection, name, rows, columns)
    except Exception:
        connection.close()
        os.remove(temporary)
        raise
    db.install_db_file(connection, temporary, root)


def merge_tables(root, data):
    connection = db.connect(root)
    try:
        with connection:
            for name, (columns, rows) in data.items():
                if schema.TABLES[name][2]:
                    db.insert(connection, name, rows, columns, mode="replace")
                    continue
                quoted = ", ".join('"%s"' % column for column in columns)          # no key: add what is missing
                present = set(connection.execute("SELECT %s FROM %s" % (quoted, name)).fetchall())
                db.insert(connection, name, [row for row in rows if tuple(row) not in present], columns)
    finally:
        connection.close()


# ----------------------------------------------------------------------------------------------- import a workbook
def read_workbook(path):
    """({table: rows}, [report lines]) from a garden_plan .ods; report lines starting ERROR refuse the import."""
    if not os.path.exists(path):
        raise GardenError("No such file: %s" % path)
    try:
        items, report = imp_ods.read_workbook(path)
    except ValueError as error:
        raise GardenError(str(error))
    rows = {name: imp_ods.to_rows(name, items.get(name, [])) for name in schema.TABLES}
    for name, table_rows in rows.items():
        duplicates = imp_ods.duplicate_keys(name, table_rows)
        if duplicates:
            report.append("ERROR: %s: duplicate key(s) %s" % (name, "; ".join(duplicates[:10])))
    return rows, report


def current_counts(root):
    """{table: rows} of the existing database, {} when unreadable, None when there is none."""
    if not os.path.exists(db.db_path(root)):
        return None
    connection = db.connect(root, readonly=True, check_version=False)
    try:
        return db.counts(connection)
    except sqlite3.Error:
        return {}
    finally:
        connection.close()


def install_workbook_rows(root, rows, source_path):
    """Replace the database with a workbook's rows (read_workbook), in one step, keeping the shipped crops the
    garden has and the workbook doesn't list (#307). Returns {"path", "backup", "kept_shipped": [variety names]}."""
    path = db.db_path(root)
    backup = db.backup(path, root, "before-import") if os.path.exists(path) else None
    kept = kept_across_import(root, path, rows)
    rows, kept_shipped = with_shipped_crops_kept(root, path, rows)
    connection, temporary = db.new_db_file(root)
    try:
        for name, table_rows in rows.items():
            if name not in kept:
                db.insert(connection, name, table_rows)
        for name, (columns, table_rows) in kept.items():
            db.insert(connection, name, table_rows, columns)
        connection.execute("INSERT INTO meta VALUES ('imported_from', ?)", (os.path.abspath(source_path),))
    except Exception:
        connection.close()
        os.remove(temporary)
        raise
    db.install_db_file(connection, temporary, root)
    return {"path": path, "backup": backup, "kept_shipped": kept_shipped}


# The tables of a crop that garden ships, kept when a workbook doesn't list the crop (#307)
SHIPPED_CROP_TABLES = ("varieties", "market_prices", "planting_templates")


def with_shipped_crops_kept(root, path, workbook_rows):
    """The workbook's rows, plus the garden's rows for every crop garden ships that the workbook doesn't list.

    A workbook made by an older garden (or the 2027 test fixture) predates the crops shipped since; importing it
    used to drop them, templates and all (#307, found reviewing #287). A crop counts when the shipped data has it
    and the garden had it before the import: one the gardener deleted from the garden stays deleted. The garden's
    own rows are kept (rule 4), with their provenance. Returns (rows, [variety names kept])."""
    shipped = paths.shipped_data()
    garden = garden_tables(root, path, SHIPPED_CROP_TABLES + ("provenance",))
    rows = dict(workbook_rows)
    added_keys = {}

    for name in SHIPPED_CROP_TABLES:
        shipped_keys = table_keys(name, textio.read_table(name, shipped))
        workbook_keys = {key_of(name, row) for row in rows.get(name, [])}
        additions = [row for row in garden.get(name, [])
                     if key_of(name, row) in shipped_keys and key_of(name, row) not in workbook_keys]
        if additions:
            rows[name] = list(rows.get(name, [])) + renumbered(name, additions, rows.get(name, []))
            added_keys[name] = {key_of(name, row)[0] for row in additions}

    kept_provenance = [row for row in garden.get("provenance", [])
                       if row[0] in added_keys and row[1] in added_keys[row[0]]]
    if kept_provenance:
        have = {key_of("provenance", row) for row in rows.get("provenance", [])}
        rows["provenance"] = list(rows.get("provenance", [])) + [row for row in kept_provenance
                                                                 if key_of("provenance", row) not in have]
    return rows, sorted(added_keys.get("varieties", ()))


def garden_tables(root, path, names):
    """{table: [rows as tuples, in the table's column order]}: from the database, or (a new garden) its text."""
    found = {}
    old = db.connect(root, readonly=True) if os.path.exists(path) else None
    try:
        for name in names:
            columns = textio.table_cols(name)
            if old is not None:
                try:
                    found[name] = [tuple(row) for row in old.execute(
                        "SELECT %s FROM %s" % (", ".join('"%s"' % column for column in columns), name))]
                except sqlite3.Error:
                    found[name] = []
                continue
            found[name] = [tuple(row) for row in in_column_order(name, textio.read_table(name, root))]
    finally:
        if old is not None:
            old.close()
    return found


def in_column_order(name, read):
    """A text table's rows (read_table) as tuples in the table's column order."""
    if read is None:
        return []
    header, table_rows = read
    columns = textio.table_cols(name)
    return [tuple(dict(zip(header, row)).get(column) for column in columns) for row in table_rows]


def table_keys(name, read):
    return {key_of(name, row) for row in in_column_order(name, read)}


def key_of(name, row):
    """A row's key (its key columns' values) as a tuple."""
    columns = textio.table_cols(name)
    return tuple(row[columns.index(column)] for column in schema.TABLES[name][2])


def renumbered(name, additions, existing):
    """The added rows, their `ord` (where the table has one) after the workbook's, so they sort last."""
    columns = textio.table_cols(name)
    if "ord" not in columns:
        return additions
    position = columns.index("ord")
    highest = max([row[position] or 0 for row in existing] + [0])
    return [row[:position] + (highest + 10 * (index + 1),) + row[position + 1:]
            for index, row in enumerate(additions)]


# What a workbook doesn't hold, and an import must not lose: the garden log (#154) and the short codes (#229).
KEPT_ACROSS_IMPORT = ["journal"] + list(schema.RELATED_COLS) + ["system_codes", "user_codes"]


def kept_across_import(root, path, workbook_rows):
    """{table: (columns, rows)} to carry into the new database: from the old one, or (a new garden) from its text."""
    kept = {}
    old = db.connect(root, readonly=True) if os.path.exists(path) else None
    try:
        for name in KEPT_ACROSS_IMPORT:
            if workbook_rows.get(name):              # a workbook that does carry it wins
                continue
            if old is not None:
                try:
                    columns = textio.table_cols(name)
                    table_rows = old.execute("SELECT %s FROM %s" % (", ".join('"%s"' % c for c in columns),
                                                                    name)).fetchall()
                except sqlite3.Error:                  # an older database without the table
                    continue
            else:
                read = textio.read_table(name, root)
                if read is None:
                    continue
                columns, table_rows = read
            kept[name] = (columns, table_rows)
    finally:
        if old is not None:
            old.close()
    return kept


# ----------------------------------------------------------------------------------------------- dump
def stale_text(root):
    connection = db.connect(root, readonly=True)
    try:
        return textio.stale_files(connection, root)
    finally:
        connection.close()


def dump_text(root):
    """Bring the calculated results up to date, then write every text file that differs from the database.
    A garden with no plan yet (#113) still dumps its shared data; "skipped" then says why nothing was calculated.
    Returns {"calculated": [paths], "written": [paths], "skipped": why, or None}."""
    from . import model
    connection = db.connect(root)
    try:
        outcome = model.update(connection, root, skip_if_no_plan=True)
    finally:
        connection.close()
    calculated = outcome["written"]

    connection = db.connect(root, readonly=True)
    try:
        stale = textio.stale_files(connection, root)
        texts = textio.render_all(connection) if stale else {}
    finally:
        connection.close()
    written = []
    for relative in stale:
        textio.write_if_changed(os.path.join(root, relative), texts[relative])
        written.append(os.path.join(root, relative))
    return {"calculated": calculated, "written": written, "skipped": outcome["skipped"]}


# ----------------------------------------------------------------------------------------------- migrate
def migrate(connection, migrations=None, target=None):
    """Apply the schema migrations after the connection's version, up to target. Returns the versions reached."""
    migrations = schema.MIGRATIONS if migrations is None else migrations
    target = schema.SCHEMA_VERSION if target is None else target
    version = db.user_version(connection)
    done = []
    if target < version:
        return revert(connection, target)
    while version < target:
        steps = migrations.get(version + 1)
        if steps is None:
            raise GardenError("No migration from schema v%d to v%d." % (version, version + 1))
        with connection:
            for statement in steps:
                try:
                    connection.execute(statement)
                except sqlite3.OperationalError as error:
                    # adding a column a table already has (made at the current version) is already done
                    if not ("duplicate column name" in str(error) and " ADD COLUMN " in statement.upper()):
                        raise
            connection.execute("PRAGMA user_version = %d" % (version + 1))
        version += 1
        done.append(version)
    return done


def revert(connection, target, reverts=None):
    """Take the database back down to schema `target`, one version at a time (schema.REVERTS). What the newer
    versions added is dropped, data included. Returns the versions reverted, newest first."""
    reverts = schema.REVERTS if reverts is None else reverts
    version = db.user_version(connection)
    done = []
    while version > target:
        steps = reverts.get(version)
        if steps is None:
            raise GardenError("No revert from schema v%d to v%d." % (version, version - 1))
        with connection:
            for statement in steps:
                connection.execute(statement)
            connection.execute("PRAGMA user_version = %d" % (version - 1))
        done.append(version)
        version -= 1
    return done


def pending_migrations(root):
    """(current version, [versions to apply]); GardenError when the database is newer than this garden."""
    connection = db.connect(root, check_version=False)
    try:
        version = db.user_version(connection)
    finally:
        connection.close()
    if version > schema.SCHEMA_VERSION:
        raise GardenError("Database schema v%d is newer than this garden (v%d)." % (version, schema.SCHEMA_VERSION))
    return version, list(range(version + 1, schema.SCHEMA_VERSION + 1))


def migrate_database(root, target=None):
    """Back up, then migrate the garden's database to this garden's schema (or to `target`, up or down).
    Returns {"backup", "done"}: the versions migrated to (or, going down, reverted from)."""
    target = schema.SCHEMA_VERSION if target is None else target
    connection = db.connect(root, check_version=False)
    try:
        version = db.user_version(connection)
    finally:
        connection.close()
    if version == target:
        return {"backup": None, "done": []}
    backup = db.backup(db.db_path(root), root, "before-migrate" if target > version else "before-revert")
    connection = db.connect(root, check_version=False)
    try:
        done = migrate(connection, target=target)
        if target > version:
            refill_from_text(connection, root)
        return {"backup": backup, "done": done}
    finally:
        connection.close()


def refill_from_text(connection, root):
    """A table a migration (re)created comes back empty: fill it from the garden's text, where there is some (the
    shipped short codes, or a log saved before a revert). Tables with rows are left alone. Returns the tables filled."""
    filled = []
    present = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    for name in schema.TABLES:
        if name not in present or connection.execute("SELECT 1 FROM %s LIMIT 1" % name).fetchone():
            continue
        read = textio.read_table(name, root)
        if not read or not read[1]:
            continue
        columns, rows = read
        known = set(textio.table_cols(name)) | {"ord"}
        keep = [index for index, column in enumerate(columns) if column in known]
        with connection:
            db.insert(connection, name, [[row[index] for index in keep] for row in rows],
                      [columns[index] for index in keep])
        filled.append(name)
    return filled


# ----------------------------------------------------------------------------------------------- query
def query(connection, sql):
    """(column names, rows) of a read-only query; GardenError for SQL errors and anything that would write."""
    connection.execute("PRAGMA query_only = ON")
    try:
        cursor = connection.execute(sql)
    except sqlite3.Error as error:
        raise GardenError("SQL error: %s" % error)
    if not cursor.description:
        return [], []
    return [description[0] for description in cursor.description], cursor.fetchall()
