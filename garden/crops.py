"""The varieties table and its provenance, as functions (#28): list, show, set, alias.

Every value on the Varieties table has a provenance row: researched (with its source), estimated (inherited from a
generic profile, unverified) or user (you changed it). `garden crops set` and an edit pulled from the workbook
(`garden sheet pull`) both record "user", so the two paths leave the same trail.

No printing, no prompts (#25): the `garden crops ...` modules only parse and print.
"""
import datetime
import json
import os

from . import codes, paths, schema
from .db import GardenError

PROVENANCE_KINDS = ("researched", "estimated", "user")
KEY_COLUMN = "variety"
NOT_SETTABLE = {"variety"}                 # the key: `garden seed rename` moves a variety with its plantings


# ----------------------------------------------------------------------------------------------- reading
def variety_columns(connection):
    return [row[1] for row in connection.execute("PRAGMA table_info(varieties)") if row[1] != "ord"]


def provenance_of(connection, variety=None):
    """{(variety, column): (provenance, source)} for the varieties table (one variety, or all)."""
    query = 'SELECT key, "column", provenance, source FROM provenance WHERE table_name = \'varieties\''
    parameters = ()
    if variety is not None:
        query += " AND key = ?"
        parameters = (variety,)
    return {(key, column): (kind, source) for key, column, kind, source in connection.execute(query, parameters)}


def enabled_varieties(connection):
    query = ("SELECT DISTINCT p.species_variety FROM plantings p WHERE COALESCE(p.bags_to_plant, 0) > 0")
    names = {name for (name,) in connection.execute(query)}
    return {name.split(" — ")[0] for name in names}


def resolve_variety(connection, name, allow_prefix=True):
    """The varieties row NAME means: its short code (s0028, #229), else the exact name, else the name in any case,
    else (allow_prefix) the only variety that has every word of NAME, in any order and any case (codes.matches:
    "henry" and "KING good" find Good King Henry). GardenError when it's ambiguous or unknown, listing the
    candidates with their codes, so the next try can be the code.

    allow_prefix=False (crops set) takes only a code or the exact name, so a change can't land on a variety the
    grower didn't mean; the candidates are still offered."""
    name = codes.resolve(connection, "variety", name)
    names = [variety for (variety,) in connection.execute("SELECT variety FROM varieties ORDER BY ord")]
    if name in names:
        return name

    same_ignoring_case = [variety for variety in names if variety.lower() == name.lower()]
    if len(same_ignoring_case) == 1:
        return same_ignoring_case[0]

    matching = [variety for variety in names if codes.matches(variety, name)]
    if not allow_prefix and matching:
        raise GardenError("no variety named exactly %r; give the name or the code of the one you mean:\n%s"
                          % (name, _with_codes(connection, matching)))
    if len(matching) == 1:
        return matching[0]
    if matching:
        raise GardenError("%r matches %d varieties; give the code of the one you mean:\n%s"
                          % (name, len(matching), _with_codes(connection, matching)))
    raise GardenError("no variety %r (garden find %s, or garden crops list, shows them)" % (name, name))


def _with_codes(connection, varieties, most=8):
    """The candidates, one a line, code first, so the next try can be the code (@hesco, 2026-12-13):
        s0027 Good King Henry
        s0028 Good King Henry (variety TBD)"""
    variety_codes = codes.codes_by_name(connection, "variety")
    listed = ["  %s %s" % (variety_codes[variety], variety) if variety_codes.get(variety) else "  " + variety
              for variety in sorted(varieties[:most], key=lambda variety: variety_codes.get(variety) or variety)]
    if len(varieties) > most:
        listed.append("  (and %d more: garden find shows them all)" % (len(varieties) - most))
    return "\n".join(listed)


def list_varieties(connection, enabled_only=False, unresearched=None, blank=None):
    """[{"code", "variety", "enabled", "annual_perennial", "researched", "estimated", "user", "unsourced", "value"}] in table
    order. unresearched=FIELD keeps the varieties whose FIELD isn't researched yet: blank, or estimated (inherited
    from a generic profile, unchecked): the research to-do list. blank=FIELD keeps only those with no value at all."""
    columns = variety_columns(connection)
    for field in (unresearched, blank):
        if field is not None and field not in columns:
            raise GardenError("no field %r on Varieties (fields: %s)" % (field, ", ".join(columns[1:])))
    field = unresearched if unresearched is not None else blank
    enabled = enabled_varieties(connection)
    provenance = provenance_of(connection)
    variety_codes = codes.codes_by_name(connection, "variety")
    rows = connection.execute("SELECT * FROM varieties ORDER BY ord").fetchall()
    names = [description[0] for description in connection.execute("SELECT * FROM varieties LIMIT 0").description]

    listed = []
    for values in rows:
        row = dict(zip(names, values))
        variety = row[KEY_COLUMN]
        if enabled_only and variety not in enabled:
            continue
        if unresearched is not None and not needs_research(row.get(field), provenance.get((variety, field))):
            continue
        if blank is not None and row.get(field) not in (None, ""):
            continue
        summary = variety_summary(row, columns, provenance, variety in enabled, field)
        summary["code"] = variety_codes.get(variety, "")
        listed.append(summary)
    return listed


def needs_research(value, provenance):
    return value in (None, "") or (provenance is not None and provenance[0] == "estimated")


def variety_summary(row, columns, provenance, enabled, field):
    variety = row[KEY_COLUMN]
    counts = dict.fromkeys(PROVENANCE_KINDS + ("unsourced",), 0)
    for column in columns[1:]:
        if row.get(column) in (None, ""):
            continue
        kind = provenance.get((variety, column), ("unsourced", None))[0]
        counts[kind if kind in counts else "unsourced"] += 1
    summary = {"variety": variety, "enabled": enabled, "annual_perennial": row.get("annual_perennial")}
    summary.update(counts)
    if field is not None:
        summary["value"] = row.get(field)
        summary["provenance"] = provenance.get((variety, field), (None, None))[0]
    return summary


def show_variety(connection, name, fields=None):
    """{"code", "variety", "enabled", "plantings": n, "fields": [{"field", "value", "provenance", "source"}]}.
    fields=[...] keeps only those (garden crops show kale days_to_harvest); GardenError names the fields there are."""
    variety = resolve_variety(connection, name)
    columns = variety_columns(connection)
    unknown = [field for field in fields or () if field not in columns[1:]]
    if unknown:
        raise GardenError("no field %s on Varieties (fields: %s)" % (", ".join(map(repr, unknown)),
                                                                   ", ".join(columns[1:])))
    row = dict(zip(columns, connection.execute(
        "SELECT %s FROM varieties WHERE variety = ?" % ", ".join('"%s"' % column for column in columns),
        (variety,)).fetchone()))
    provenance = provenance_of(connection, variety)
    plantings = connection.execute("SELECT COUNT(*) FROM plantings WHERE species_variety = ? OR species_variety LIKE ?",
                                   (variety, variety + " — %")).fetchone()[0]
    shown = []
    for column in fields or columns[1:]:
        kind, source = provenance.get((variety, column), (None, None))
        shown.append({"field": column, "value": row[column], "provenance": kind, "source": source})
    return {"code": codes.codes_by_name(connection, "variety").get(variety, ""), "variety": variety,
            "enabled": variety in enabled_varieties(connection), "plantings": plantings, "fields": shown}


def split_fields(connection, words):
    """(the variety's words, the field names at the end): `kale dwarf days_to_harvest` -> (kale dwarf, [days_to_harvest]).
    Trailing words that are a Varieties field are fields; the rest name the variety."""
    ordered = variety_columns(connection)[1:]
    columns = set(ordered)
    words = list(words)
    fields = []
    while len(words) > 1 and (words[-1] in columns or "_" in words[-1]):
        if words[-1] not in columns:        # field-shaped (days_to_harvst), so not part of a name: say what there is
            raise GardenError("no field %r on Varieties (fields: %s)" % (words[-1], ", ".join(ordered)))
        fields.insert(0, words.pop())
    return words, fields


# ----------------------------------------------------------------------------------------------- changing
def typed_value(column, text):
    """The value as the table keeps it: text columns stay text; numbers become int or float; '' means blank."""
    if text is None or str(text).strip() == "":
        return None
    if column in schema.TEXT_COLS:
        return str(text)
    for convert in (int, float):
        try:
            return convert(str(text))
        except ValueError:
            continue
    return str(text)


def set_value(connection, name, field, text, source=None, today=None, data_folder=None):
    """Change one value of a variety and record its provenance as "user" with the source given (or a note to add
    one). A blank value clears the field and its provenance. Returns {"variety", "field", "old", "new",
    "provenance", "source", "where"}. The caller commits.

    NAME may also be a generic crop of crop_reference.json (with data_folder given): the value and its provenance
    are then written there (#41), for every variety that inherits from it later."""
    try:
        variety = resolve_variety(connection, name, allow_prefix=False)     # a change needs the exact name
    except GardenError:
        if data_folder is None or not is_reference_crop(data_folder, name):
            raise
        return set_reference_value(data_folder, name, field, text, source, today)
    if field in NOT_SETTABLE:
        raise GardenError("%s is the key; rename a variety with `garden seed rename`" % field)
    if field not in variety_columns(connection):
        raise GardenError("no field %r on Varieties (fields: %s)" % (field, ", ".join(variety_columns(connection)[1:])))

    old = connection.execute('SELECT "%s" FROM varieties WHERE variety = ?' % field, (variety,)).fetchone()[0]
    new = typed_value(field, text)
    connection.execute('UPDATE varieties SET "%s" = ? WHERE variety = ?' % field, (new, variety))

    today = (today or datetime.date.today()).isoformat()
    source = source or "set with `garden crops set` %s (add the source)" % today
    if new is None:
        connection.execute("DELETE FROM provenance WHERE table_name = 'varieties' AND key = ? AND \"column\" = ?",
                           (variety, field))
        source = None
    else:
        connection.execute("INSERT OR REPLACE INTO provenance VALUES ('varieties', ?, ?, 'user', ?)",
                           (variety, field, source))
    return {"variety": variety, "field": field, "old": old, "new": new,
            "provenance": "user" if new is not None else None, "source": source, "where": "varieties"}


def is_reference_crop(data_folder, name):
    with open(paths.crop_reference(data_folder), encoding="utf-8") as reference_file:
        return name in json.load(reference_file).get("crops", {})


def set_reference_value(data_folder, crop, field, text, source=None, today=None):
    """Change a generic crop's value in the garden's crop_reference.json, with its provenance."""
    reference_path = writable_reference(data_folder)
    with open(reference_path, encoding="utf-8") as reference_file:
        reference = json.load(reference_file)
    if field not in reference.get("fields", []):
        raise GardenError("no field %r in crop_reference.json (fields: %s)" % (field, ", ".join(reference["fields"])))

    entry = reference["crops"][crop]
    old = entry["values"].get(field)
    new = typed_value(field, text)
    entry["values"][field] = new
    provenance = entry.setdefault("provenance", {})
    today = (today or datetime.date.today()).isoformat()
    source = source or "set with `garden crops set` %s (add the source)" % today
    if new is None:
        provenance.pop(field, None)
        source = None
    else:
        provenance[field] = {"provenance": "user", "source": source}

    with open(reference_path, "w", encoding="utf-8") as reference_file:
        json.dump(reference, reference_file, indent=1, ensure_ascii=False)
        reference_file.write("\n")
    return {"variety": crop, "field": field, "old": old, "new": new,
            "provenance": "user" if new is not None else None, "source": source, "where": reference_path}


# ----------------------------------------------------------------------------------------------- aliases
def add_alias(connection, data_folder, crop, alias, replace=False):
    """Make ALIAS find CROP in `plant enable` and seed ingest: written to the garden's crop_reference.json.

    CROP is a Varieties row (usually a '(variety TBD)' one: the alias goes to aliases_to_rows) or a generic crop of
    crop_reference.json (the alias joins its aliases). Returns {"alias", "target", "kind", "file", "replaced"}."""
    reference_path = writable_reference(data_folder)
    with open(reference_path, encoding="utf-8") as reference_file:
        reference = json.load(reference_file)

    alias_key = " ".join(alias.lower().split())
    current = existing_alias_target(reference, alias_key)
    target, kind = alias_target(connection, reference, crop)
    if current and current != target and not replace:
        raise GardenError("%r already finds %r; --replace to point it at %r" % (alias, current, target))

    remove_alias(reference, alias_key)
    if kind == "row":
        reference.setdefault("aliases_to_rows", {})[alias_key] = target
    else:
        reference["crops"][target].setdefault("aliases", []).append(alias_key)

    with open(reference_path, "w", encoding="utf-8") as reference_file:
        json.dump(reference, reference_file, indent=1, ensure_ascii=False)
        reference_file.write("\n")
    return {"alias": alias_key, "target": target, "kind": kind, "file": reference_path,
            "replaced": current if current and current != target else None}


def writable_reference(data_folder):
    """The garden's own crop_reference.json (copied from the shipped one the first time)."""
    path = os.path.join(data_folder, "crops", "crop_reference.json")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(paths.crop_reference(data_folder), encoding="utf-8") as shipped, \
                open(path, "w", encoding="utf-8") as own:
            own.write(shipped.read())
    return path


def alias_target(connection, reference, crop):
    """(target, "row" or "reference"): a variety named exactly CROP, else a generic crop named CROP, else the only
    variety whose name starts with CROP."""
    try:
        return resolve_variety(connection, crop, allow_prefix=False), "row"
    except GardenError:
        pass
    generic_crops = reference.get("crops", {})
    matches = [name for name in generic_crops if name.lower() == crop.lower()]
    if len(matches) == 1:
        return matches[0], "reference"
    try:
        return resolve_variety(connection, crop), "row"
    except GardenError:
        raise GardenError("%r is neither a variety nor a generic crop of crop_reference.json" % crop) from None


def existing_alias_target(reference, alias_key):
    if alias_key in reference.get("aliases_to_rows", {}):
        return reference["aliases_to_rows"][alias_key]
    for name, crop in reference.get("crops", {}).items():
        if alias_key in [" ".join(alias.lower().split()) for alias in crop.get("aliases", [])]:
            return name
    return None


def remove_alias(reference, alias_key):
    reference.get("aliases_to_rows", {}).pop(alias_key, None)
    for crop in reference.get("crops", {}).values():
        if "aliases" in crop:
            crop["aliases"] = [alias for alias in crop["aliases"] if " ".join(alias.lower().split()) != alias_key]
