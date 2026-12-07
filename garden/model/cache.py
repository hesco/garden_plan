"""Keep the calculated results in the database and as text, so they are read rather than recalculated.

The results are a cache: they can always be made again from the inputs, so they are not part of the schema version
and not part of the shared data. Each result table is dropped and written again as a whole, in one short transaction.
The fingerprint of the inputs they were made from is kept in the meta table; when the inputs change, the results are
stale and `refresh()` makes them again.

Text copies go to data/local/calculated/<table>.csv (with your plan, gitignored), for reading, diffing and the report.
"""
import datetime
import hashlib
import os

from .. import textio

FINGERPRINT_KEY = "calculated_from"
TEXT_FOLDER = os.path.join("local", "calculated")

KEY_COLUMNS = {                        # result table: the columns that identify a row
    "plantings": ["species_variety", "planting_id", "row_type", "planting_number"],
    "market_prices": ["variety"],
    "seed_costs": ["seed_cost_ord"],
    "seed_vendors": ["vendor"],
    "varieties": ["variety"],
    "weekly": ["week_start"],
    "budget_weeks": ["week_start"],
    "budget_bag_sizes": ["bag_size_gal"],
    "summary": ["section", "item"],
}


def table_name(result):
    return "calculated_" + result


def inputs_fingerprint(con):
    """A short hash of every input table, as the text dump writes them."""
    digest = hashlib.sha256()
    for relative_path, text in sorted(textio.render_all(con).items()):
        digest.update(relative_path.encode() + b"\0" + text.encode() + b"\0")
    return digest.hexdigest()[:16]


def stored_fingerprint(con):
    row = con.execute("SELECT value FROM meta WHERE key = ?", (FINGERPRINT_KEY,)).fetchone()
    return row[0] if row else None


def is_current(con):
    return stored_fingerprint(con) == inputs_fingerprint(con)


def store(con, tables, fingerprint):
    """Replace every result table. tables: {result: (columns, rows as lists)}."""
    with con:
        for result, (columns, rows) in tables.items():
            name = table_name(result)
            quoted_columns = ", ".join('"%s"' % column for column in columns)
            con.execute('DROP TABLE IF EXISTS "%s"' % name)
            con.execute('CREATE TABLE "%s" (%s)' % (name, quoted_columns))
            placeholders = ", ".join("?" for _ in columns)
            con.executemany('INSERT INTO "%s" VALUES (%s)' % (name, placeholders),
                            [[storable(value) for value in row] for row in rows])
        con.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (FINGERPRINT_KEY, fingerprint))


def read(con, result):
    """[dict] of one stored result table, in stored order."""
    cursor = con.execute('SELECT * FROM "%s" ORDER BY rowid' % table_name(result))
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, values)) for values in cursor]


def write_text(con, data_folder):
    """Write data/local/calculated/<result>.csv for every stored result; returns the paths that changed."""
    folder = os.path.join(data_folder, TEXT_FOLDER)
    os.makedirs(folder, exist_ok=True)
    changed = []
    for result in KEY_COLUMNS:
        name = table_name(result)
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone():
            continue
        cursor = con.execute('SELECT * FROM "%s" ORDER BY rowid' % name)
        columns = [column[0] for column in cursor.description]
        path = os.path.join(folder, result + ".csv")
        if textio.write_if_changed(path, textio.render(columns, cursor.fetchall())):
            changed.append(path)
    return changed


def storable(value):
    """Dates as ISO text; everything else as it is."""
    if isinstance(value, datetime.date):
        return value.isoformat()
    return value
