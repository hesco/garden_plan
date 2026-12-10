"""Send your corrections to the shared data back to the project (#71): a row-level patch, not a git merge.

Your garden keeps its own copy of the shared reference data (crops, seeds, templates, crop_reference.json). When you
correct a crop fact or record a seed price, the change lives only in your garden: the garden's repository and the
program's repository have unrelated histories, so git cannot carry it across. Instead:

    garden data export-shared            in your garden: what differs from the data the program shipped
    garden data import-shared PATCH      in a code checkout: apply it to data/, then review, commit, open a PR

A patch is JSON: per table, rows added, changed (only the columns that changed, with old and new values) and removed,
keyed the way the tables are keyed; and crops and aliases of crop_reference.json. Rows whose provenance is "estimated"
are flagged (rule 8). Applying refuses, per row, any change whose old value is not what the target holds now (a
conflict), and applies the rest.

No printing (#25): functions return data; the two command modules print.
"""
import datetime
import json
import os

from . import paths, schema, textio, version
from .db import GardenError

PATCH_FORMAT = 1
ORDER_COLUMN = "ord"
REFERENCE_FILE = os.path.join("crops", "crop_reference.json")


# ----------------------------------------------------------------------------------------------- rows and keys
def shared_tables():
    return [name for name in schema.TABLES if textio.is_shared(name)]


def compared_columns(name):
    """Every column but the sort order: moving a row is not a correction."""
    return [column for column in textio.table_cols(name) if column != ORDER_COLUMN]


def row_key(name, row):
    """The row's key: its primary key columns, or every compared column for a table without one (seed costs)."""
    key_columns = schema.TABLES[name][2] or compared_columns(name)
    return tuple(textio.fmt(row.get(column)) for column in key_columns)


def rows_from_text(name, data_folder):
    table = textio.read_table(name, data_folder)
    if table is None:
        return []
    header, rows = table
    return [dict(zip(header, row)) for row in rows]


def rows_from_database(connection, name):
    columns = textio.table_cols(name)
    quoted = ", ".join('"%s"' % column for column in columns)
    return [dict(zip(columns, row)) for row in connection.execute("SELECT %s FROM %s" % (quoted, name))]


def estimated_keys(connection):
    """{(table, key)} of rows with at least one value whose provenance is "estimated"."""
    return {(table, key) for table, key in connection.execute(
        "SELECT DISTINCT table_name, key FROM provenance WHERE provenance = 'estimated'")}


# ----------------------------------------------------------------------------------------------- export
def table_changes(name, garden_rows, shipped_rows):
    """{"added": [row], "changed": [{"key", "columns": {column: [old, new]}}], "removed": [{"key", "row"}]}."""
    columns = compared_columns(name)
    garden_by_key = {row_key(name, row): row for row in garden_rows}
    shipped_by_key = {row_key(name, row): row for row in shipped_rows}
    changes = {"added": [], "changed": [], "removed": []}

    for key, row in garden_by_key.items():
        shipped = shipped_by_key.get(key)
        if shipped is None:
            changes["added"].append({column: row.get(column) for column in columns})
            continue
        differing = {column: [shipped.get(column), row.get(column)] for column in columns
                     if textio.fmt(shipped.get(column)) != textio.fmt(row.get(column))}
        if differing:
            changes["changed"].append({"key": list(key), "columns": differing})
    for key, row in shipped_by_key.items():
        if key not in garden_by_key:
            changes["removed"].append({"key": list(key), "row": {column: row.get(column) for column in columns}})
    return changes


def reference_changes(garden_reference, shipped_reference):
    """Crops added or changed, and aliases added or changed, in crop_reference.json."""
    garden_crops = garden_reference.get("crops", {})
    shipped_crops = shipped_reference.get("crops", {})
    crops = {name: crop for name, crop in garden_crops.items() if shipped_crops.get(name) != crop}
    garden_aliases = garden_reference.get("aliases_to_rows", {})
    shipped_aliases = shipped_reference.get("aliases_to_rows", {})
    aliases = {alias: row for alias, row in garden_aliases.items() if shipped_aliases.get(alias) != row}
    return {"crops": crops, "aliases_to_rows": aliases}


def read_json(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as json_file:
        return json.load(json_file)


def export_patch(connection, data_folder, shipped_folder=None, today=None):
    """The patch from what the program shipped to this garden's shared data (read from its database)."""
    shipped_folder = shipped_folder or paths.shipped_data()
    if os.path.realpath(shipped_folder) == os.path.realpath(data_folder):
        raise GardenError("this data folder is the program's own data/: there is nothing to compare it with "
                          "(export-shared runs in a garden made by `garden init`)")
    estimated = estimated_keys(connection)
    tables = {}
    for name in shared_tables():
        changes = table_changes(name, rows_from_database(connection, name), rows_from_text(name, shipped_folder))
        if not any(changes.values()):
            continue
        for row in changes["added"]:
            key_value = row.get("variety") or row.get("key")
            row_is_estimate = (name, key_value) in estimated
            if row_is_estimate:
                row["_estimated"] = True
        tables[name] = changes

    reference = reference_changes(read_json(os.path.join(data_folder, REFERENCE_FILE)),
                                  read_json(os.path.join(shipped_folder, REFERENCE_FILE)))
    return {
        "format": PATCH_FORMAT,
        "schema_version": schema.SCHEMA_VERSION,
        "garden_version": version.describe(),
        "made": (today or datetime.date.today()).isoformat(),
        "tables": tables,
        "crop_reference": reference if any(reference.values()) else {},
    }


def patch_summary(patch):
    """{table: (added, changed, removed)} plus "crop_reference": (crops, aliases)."""
    summary = {name: (len(changes["added"]), len(changes["changed"]), len(changes["removed"]))
               for name, changes in patch["tables"].items()}
    reference = patch.get("crop_reference") or {}
    if reference:
        summary["crop_reference"] = (len(reference.get("crops", {})), len(reference.get("aliases_to_rows", {})))
    return summary


# ----------------------------------------------------------------------------------------------- import
def apply_patch(patch, data_folder, dry_run=False):
    """Apply a patch to a data folder's text (a code checkout's data/). Returns {"applied": {table: n},
    "conflicts": [text]}. Rows that conflict are skipped; the rest is written unless dry_run."""
    if patch.get("format") != PATCH_FORMAT:
        raise GardenError("not a garden shared-data patch (format %r)" % patch.get("format"))
    if patch.get("schema_version", 0) > schema.SCHEMA_VERSION:
        raise GardenError("the patch was made with schema v%s; this garden knows v%d: update garden first"
                          % (patch["schema_version"], schema.SCHEMA_VERSION))
    applied, conflicts, texts = {}, [], {}
    for name, changes in patch.get("tables", {}).items():
        if name not in schema.TABLES or not textio.is_shared(name):
            conflicts.append("%s: not a shared table; skipped" % name)
            continue
        rows = rows_from_text(name, data_folder)
        count = apply_table_changes(name, rows, changes, conflicts)
        if count:
            applied[name] = count
            texts[name] = rendered(name, rows)

    reference_count = apply_reference_changes(patch.get("crop_reference") or {}, data_folder, dry_run)
    if reference_count:
        applied["crop_reference"] = reference_count
    if not dry_run:
        for name, text in texts.items():
            textio.write_if_changed(textio.table_path(name, data_folder), text)
    return {"applied": applied, "conflicts": conflicts}


def apply_table_changes(name, rows, changes, conflicts):
    by_key = {row_key(name, row): row for row in rows}
    count = 0

    for added in changes.get("added", []):
        clean = {column: value for column, value in added.items() if not column.startswith("_")}
        key = row_key(name, clean)
        if key in by_key:
            if any(textio.fmt(by_key[key].get(column)) != textio.fmt(value) for column, value in clean.items()):
                conflicts.append("%s %s: added in the patch, but already here with other values" % (name, "|".join(key)))
            continue
        if ORDER_COLUMN in textio.table_cols(name):
            clean[ORDER_COLUMN] = max([row.get(ORDER_COLUMN) or 0 for row in rows] + [0]) + 10
        rows.append(clean)
        by_key[key] = clean
        count += 1

    for changed in changes.get("changed", []):
        key = tuple(changed["key"])
        row = by_key.get(key)
        if row is None:
            conflicts.append("%s %s: changed in the patch, but not here" % (name, "|".join(key)))
            continue
        clashing = [column for column, (old, new) in changed["columns"].items()
                    if textio.fmt(row.get(column)) not in (textio.fmt(old), textio.fmt(new))]
        if clashing:
            conflicts.append("%s %s: %s changed here since the patch's version" % (name, "|".join(key), ", ".join(clashing)))
            continue
        for column, (_, new) in changed["columns"].items():
            row[column] = new
        count += 1

    for removed in changes.get("removed", []):
        key = tuple(removed["key"])
        row = by_key.get(key)
        if row is None:
            continue
        if any(textio.fmt(row.get(column)) != textio.fmt(value) for column, value in removed["row"].items()):
            conflicts.append("%s %s: removed in the patch, but changed here" % (name, "|".join(key)))
            continue
        rows.remove(row)
        del by_key[key]
        count += 1
    return count


def rendered(name, rows):
    """The table's CSV text, rows in the order `garden data dump` writes them (sort order, then key)."""
    columns = textio.table_cols(name)

    def sort_key(row):
        key = []
        for column in textio.sort_cols(name):
            value = row.get(column)
            if column == ORDER_COLUMN:
                key.append((value is None, value or 0, ""))
            else:
                key.append((value is None, 0, textio.fmt(value)))
        return key

    ordered = sorted(rows, key=sort_key)
    return textio.render(columns, [[row.get(column) for column in columns] for row in ordered])


def apply_reference_changes(reference_changes_, data_folder, dry_run):
    if not reference_changes_:
        return 0
    path = os.path.join(data_folder, REFERENCE_FILE)
    reference = read_json(path)
    count = 0
    for name, crop in reference_changes_.get("crops", {}).items():
        reference.setdefault("crops", {})[name] = crop
        count += 1
    for alias, row in reference_changes_.get("aliases_to_rows", {}).items():
        reference.setdefault("aliases_to_rows", {})[alias] = row
        count += 1
    if count and not dry_run:
        with open(path, "w", encoding="utf-8") as reference_file:
            json.dump(reference, reference_file, indent=1, ensure_ascii=False)
            reference_file.write("\n")
    return count
