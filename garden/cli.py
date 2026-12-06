"""`garden` command line. See Usage.md. Exit codes: 0 ok, 1 error, 2 usage, 3 nothing to do, 4 check found problems."""
import argparse, csv, os, sqlite3, sys
from . import __version__, schema, textio, db, imp_ods, check
from .db import GardenError

OK, ERROR, USAGE, NOTHING, PROBLEMS = 0, 1, 2, 3, 4
PLANNED = ["init", "config", "seed", "crops", "report", "images", "save", "doctor"]


class Out:
    def __init__(self, a):
        self.level = 0 if a.quiet else (2 if a.verbose else 1)

    def info(self, *m):
        if self.level >= 1:
            print(*m)

    def detail(self, *m):
        if self.level >= 2:
            print(*m)

    def err(self, *m):
        print(*m, file=sys.stderr)


def _confirm(a, out, what):
    """True if the user agreed (or passed --yes). Non-interactive runs need --yes."""
    if a.yes:
        return True
    if not sys.stdin.isatty():
        out.err("%s: pass --yes to apply (or --dry-run to preview)." % what)
        return False
    ans = input("%s? [y/N] " % what).strip().lower()
    return ans in ("y", "yes")


def _counts_table(counts, out, before=None):
    for t in schema.TABLES:
        extra = "" if before is None else "   (now %d)" % before.get(t, 0)
        out.info("  %-20s %6d%s" % (t, counts.get(t, 0), extra))


# ---------------------------------------------------------------- data dump
def cmd_dump(a, out):
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=True)
    stale = textio.stale_files(con, root)
    texts = textio.render_all(con) if stale else {}
    con.close()
    if a.check:
        if stale:
            out.info("Text dump is stale (database differs) in %s:" % root)
            for p in stale:
                out.info("  " + p)
            return PROBLEMS
        out.info("Text dump is up to date.")
        return OK
    if not stale:
        out.info("Nothing to dump: text already matches the database.")
        return NOTHING
    if a.dry_run:
        out.info("Would write:")
        for p in stale:
            out.info("  " + os.path.join(root, p))
        return OK
    for rel in stale:
        textio.write_if_changed(os.path.join(root, rel), texts[rel])
        out.info("wrote " + os.path.join(root, rel))
    return OK


# ---------------------------------------------------------------- data load
def _read_text(root, out):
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


def cmd_load(a, out):
    root = db.data_dir(a.data_dir)
    data = _read_text(root, out)
    p = db.db_path(root)
    exists = os.path.exists(p)
    mode = "merge" if a.merge else "replace"
    if a.merge and not exists:
        raise GardenError("--merge needs an existing database at %s" % p)
    out.info("Text in %s:" % root)
    _counts_table({t: len(v[1]) for t, v in data.items()}, out)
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
        if not _confirm(a, out, "Rebuild %s from text" % p):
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
    _counts_table(db.counts(con), out)
    con.close()
    return OK


# ---------------------------------------------------------------- data migrate
def migrate(con, migrations=None, target=None):
    migrations = schema.MIGRATIONS if migrations is None else migrations
    target = schema.SCHEMA_VERSION if target is None else target
    v = db.user_version(con)
    done = []
    while v < target:
        steps = migrations.get(v + 1)
        if steps is None:
            raise GardenError("No migration from schema v%d to v%d." % (v, v + 1))
        with con:
            for sql in steps:
                con.execute(sql)
            con.execute("PRAGMA user_version = %d" % (v + 1))
        v += 1
        done.append(v)
    return done


def cmd_migrate(a, out):
    root = db.data_dir(a.data_dir)
    p = db.db_path(root)
    con = db.connect(root, check_version=False)
    v = db.user_version(con)
    if v == schema.SCHEMA_VERSION:
        out.info("Schema is current (v%d). Nothing to migrate." % v)
        return NOTHING
    if v > schema.SCHEMA_VERSION:
        raise GardenError("Database schema v%d is newer than this garden (v%d)." % (v, schema.SCHEMA_VERSION))
    pending = list(range(v + 1, schema.SCHEMA_VERSION + 1))
    if a.dry_run:
        out.info("Would migrate %s from v%d through %s." % (p, v, ", ".join("v%d" % x for x in pending)))
        return OK
    out.info("backup: %s" % db.backup(p, root, "before-migrate"))
    done = migrate(con)
    con.close()
    out.info("Migrated to v%d (%s)." % (done[-1], ", ".join("v%d" % x for x in done)))
    return OK


# ---------------------------------------------------------------- data check
def cmd_check(a, out):
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=True)
    errs, warns = check.run(con)
    con.close()
    for e in errs:
        out.info("ERROR   " + e)
    for w in warns:
        out.info("WARNING " + w)
    out.info("%d error(s), %d warning(s)." % (len(errs), len(warns)))
    return PROBLEMS if errs else OK


# ---------------------------------------------------------------- data import-ods
def cmd_import(a, out):
    root = db.data_dir(a.data_dir)
    if not os.path.exists(a.file):
        raise GardenError("No such file: %s" % a.file)
    try:
        items, report = imp_ods.read_workbook(a.file)
    except ValueError as e:
        raise GardenError(str(e))
    rows = {name: imp_ods.to_rows(name, items.get(name, [])) for name in schema.TABLES}
    for name, r in rows.items():
        dup = imp_ods.duplicate_keys(name, r)
        if dup:
            report.append("ERROR: %s: duplicate key(s) %s" % (name, "; ".join(dup[:10])))
    p = db.db_path(root)
    before = None
    if os.path.exists(p):
        con = db.connect(root, readonly=True, check_version=False)
        try:
            before = db.counts(con)
        except sqlite3.Error:
            before = {}
        con.close()
    out.info("Import from %s:" % a.file)
    _counts_table({t: len(r) for t, r in rows.items()}, out, before)
    for line in report:
        out.info("  " + line)
    if any(l.startswith("ERROR") for l in report):
        out.err("Import refused: fix the errors above in the workbook.")
        return ERROR
    if a.dry_run:
        out.info("Dry run: nothing written.")
        return OK
    if before is not None:
        out.info("%s exists; importing replaces every table in it." % p)
        if not _confirm(a, out, "Replace %s with the workbook's data" % p):
            return ERROR
        out.info("backup: %s" % db.backup(p, root, "before-import"))
    con, tmp = db.new_db_file(root)
    try:
        for name, r in rows.items():
            db.insert(con, name, r)
        con.execute("INSERT INTO meta VALUES ('imported_from', ?)", (os.path.abspath(a.file),))
    except Exception:
        con.close()
        os.remove(tmp)
        raise
    db.install_db_file(con, tmp, root)
    out.info("Wrote %s. Next: `garden data check`, then `garden data dump`." % p)
    return OK


# ---------------------------------------------------------------- data schema / sql
def cmd_schema(a, out):
    print("-- garden schema v%d (PRAGMA user_version)" % schema.SCHEMA_VERSION)
    for stmt in schema.ddl().split("\n"):
        print(stmt)
    print()
    print("-- text dump (under the data dir)")
    for name, (path, _, pk, _) in schema.TABLES.items():
        print("-- %-20s %-36s key: %s" % (name, path, ", ".join(pk) if pk else "(whole row)"))
    return OK


def cmd_sql(a, out):
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=True)
    con.execute("PRAGMA query_only = ON")
    try:
        cur = con.execute(a.query)
    except sqlite3.Error as e:
        raise GardenError("SQL error: %s" % e)
    w = csv.writer(sys.stdout, lineterminator="\n")
    if cur.description:
        w.writerow([d[0] for d in cur.description])
        for r in cur:
            w.writerow([textio.fmt(v) for v in r])
    con.close()
    return OK


# ---------------------------------------------------------------- sheet
def _sheet_paths(a, root, con=None):
    from . import sheet
    out = os.path.abspath(a.output or getattr(a, "file", None) or sheet.default_out(root, con or db.connect(root, readonly=True)))
    return out


def _print_changes(changes, out):
    from . import textio as T
    n = 0
    for kind, t, key, c, old, new in changes:
        if kind == "change":
            n += 1
            k = "|".join(T.fmt(x) for x in key) if isinstance(key, tuple) else T.fmt(key)
            out.info("  %-13s %s  %s: %r -> %r" % (t, k, c, old, new))
    for kind, t, key, c, old, new in changes:
        if kind == "info":
            out.info("  NOTE %-8s %s%s" % (t, (T.fmt(key) + ": ") if key is not None else "", new))
    return n


def cmd_sheet_template(a, out):
    from . import sheet
    from .uno_session import Office
    root = db.data_dir(a.data_dir)
    dst = os.path.abspath(a.output or sheet.default_template(root))
    if not os.path.exists(a.file):
        raise GardenError("No such file: %s" % a.file)
    if a.dry_run:
        out.info("Would write template %s from %s." % (dst, a.file))
        return OK
    if os.path.exists(dst) and not _confirm(a, out, "Replace template %s" % dst):
        return ERROR
    report = []
    with Office() as lo:
        sheet.make_template(lo, a.file, dst + ".new.ods", report)
    os.replace(dst + ".new.ods", dst)
    for line in report:
        out.info("  " + line)
    out.info("Wrote template %s (%d KB)." % (dst, os.path.getsize(dst) // 1024))
    return OK


def cmd_sheet_build(a, out):
    from . import sheet
    from .uno_session import Office
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=True)
    tpl = os.path.abspath(a.template or sheet.default_template(root))
    if not os.path.exists(tpl):
        raise GardenError("No template at %s. Make one: `garden sheet template WORKBOOK.ods`." % tpl)
    dst = _sheet_paths(a, root, con)
    if os.path.exists(dst):
        props = sheet.user_props(dst)
        if sheet.PROP_BUILD in props:
            changes = [c for c in sheet.diff_sheet(con, dst) if c[0] == "change"]
            if changes and not a.force:
                out.info("%s has %d edit(s) that are not in the database:" % (dst, len(changes)))
                _print_changes(changes, out)
                out.err("Run `garden sheet pull` first, or build with --force to discard them.")
                return ERROR
        elif not a.force:
            out.err("%s exists and was not made by `garden sheet build`; use -o for another file or --force." % dst)
            return ERROR
    if a.dry_run:
        out.info("Would build %s from %s and %s." % (dst, db.db_path(root), tpl))
        return OK
    if os.path.exists(dst):
        out.detail("backup: %s" % db.backup(dst, root, "before-build"))
    report = []
    with Office() as lo:
        stamp = sheet.build(lo, con, tpl, dst, report)
    for line in report:
        out.info("  " + line)
    out.info("Built %s (stamp %s)." % (dst, stamp))
    return OK


def cmd_sheet_pull(a, out, status_only=False):
    from . import sheet
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=status_only or a.dry_run)
    src = _sheet_paths(a, root, con)
    if not os.path.exists(src):
        raise GardenError("No workbook at %s. Run `garden sheet build`." % src)
    stamp = sheet.user_props(src).get(sheet.PROP_BUILD)
    if stamp is None:
        raise GardenError("%s was not made by `garden sheet build` (no build stamp); import it with "
                          "`garden data import-ods` instead." % src)
    now = sheet.db_hash(con)
    synced = dict(con.execute("SELECT key, value FROM meta").fetchall()).get("sheet_synced:" + stamp)
    db_moved = now not in (stamp, synced)
    changes = sheet.diff_sheet(con, src)
    n = _print_changes(changes, out)
    if db_moved:
        out.info("The database changed after %s was built." % os.path.basename(src))
    if status_only:
        out.info("%d edit(s) in %s not yet pulled." % (n, src))
        return OK if n else NOTHING
    if not n:
        out.info("Nothing to pull.")
        return NOTHING
    if db_moved and not a.force:
        out.err("Refusing to pull: rebuild the sheet (`garden sheet build`) and redo the edits, or pull with --force "
                "(sheet values win for the cells listed above).")
        return ERROR
    if a.dry_run:
        out.info("Dry run: %d change(s) would be pulled." % n)
        return OK
    out.info("backup: %s" % db.backup(db.db_path(root), root, "before-pull"))
    with con:
        sheet.apply_changes(con, changes)
        con.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", ("sheet_synced:" + stamp, sheet.db_hash(con)))
    out.info("Pulled %d change(s). Next: `garden data check`, `garden data dump`." % n)
    return OK


def cmd_sheet_status(a, out):
    return cmd_sheet_pull(a, out, status_only=True)


def cmd_sheet_open(a, out):
    import shutil, subprocess
    root = db.data_dir(a.data_dir)
    src = _sheet_paths(a, root)
    if not os.path.exists(src):
        raise GardenError("No workbook at %s. Run `garden sheet build`." % src)
    exe = shutil.which("soffice") or shutil.which("xdg-open")
    if not exe:
        raise GardenError("Neither soffice nor xdg-open found.")
    subprocess.Popen([exe, src], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    out.info("Opening %s (enable macros for pair auto-balance)." % src)
    return OK


# ---------------------------------------------------------------- plant
def _ask(a, prompt, default, conv=str):
    """Prompt with a default when interactive and not --yes; otherwise the default."""
    if a.yes or not sys.stdin.isatty():
        return default
    while True:
        ans = input("%s [%s]: " % (prompt, "" if default is None else default)).strip()
        if not ans:
            return default
        try:
            return conv(ans)
        except ValueError:
            print("  not understood: %r" % ans)


def cmd_plant_enable(a, out):
    from . import plant
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=a.dry_run)
    crop, how = plant.resolve(con, a.variety)
    if crop != a.variety:
        out.info("%s has no planting templates of its own; using the %s." % (a.variety, how))
    wins = plant.windows(con, crop)
    keys = list(wins)
    if a.window:
        keys = [k for k in keys if k[0] == a.window and (not a.start_method or k[1] == a.start_method)]
        if not keys:
            raise GardenError("No %s window%s for %s. Windows: %s" % (a.window, " with start method " + a.start_method
                              if a.start_method else "", crop, "; ".join("%s/%s" % k for k in wins)))
        key = keys[0]
    else:
        if a.start_method:
            keys = [k for k in keys if k[1] == a.start_method] or keys
        if len(keys) == 1 or a.yes or not sys.stdin.isatty():
            key = keys[0]
        else:
            out.info("Windows for %s:" % crop)
            for i, k in enumerate(keys, 1):
                out.info("  %d) %s" % (i, plant.window_label(k, wins[k])))
            i = _ask(a, "Window", 1, int)
            if not 1 <= i <= len(keys):
                raise GardenError("window %d is not listed" % i)
            key = keys[i - 1]
    n0, iv0 = plant.defaults(wins[key])
    n = a.successions if a.successions is not None else _ask(a, "Successions", n0, int)
    iv = a.interval if a.interval is not None else (_ask(a, "Interval days", iv0 or 14, int) if n > 1 else iv0)
    if n < 1:
        raise GardenError("successions must be at least 1")
    if n > 1 and not iv:
        raise GardenError("successions > 1 need an --interval")
    new = plant.plan_rows(a.variety, crop, key, wins[key], n, iv, a.bags or 0)
    have = plant.existing_keys(con)
    add = [r for r in new if (r["planting_id"], r["planting_number"], r["row_type"]) not in have]
    for r in new:
        mark = "+" if r in add else "="
        out.info("  %s %-45s %-14s #%d %s %+d" % (mark, r["species_variety"], r["row_type"], r["planting_number"],
                                                 r["anchor"], r["offset_days"]))
    if not add:
        out.info("Nothing to add: these plantings are already in the plan (=).")
        return NOTHING
    out.info("%s %d row(s) (bags %s, status \"new\")%s." % ("Would add" if a.dry_run else "Adding", len(add), a.bags or 0,
             "; %d already present" % (len(new) - len(add)) if len(new) != len(add) else ""))
    if a.dry_run:
        return OK
    out.detail("backup: %s" % db.backup(db.db_path(root), root, "before-enable"))
    with con:
        plant.insert_rows(con, a.variety, crop, add)
    out.info("Next: `garden sheet build`, set bags_to_plant in the highlighted rows, `garden sheet pull`.")
    return OK


def _variety_rows(con, variety):
    return con.execute("SELECT COUNT(*) FROM plantings WHERE species_variety = ? OR species_variety LIKE ?",
                       (variety, variety + " — %")).fetchone()[0]


def cmd_plant_disable(a, out):
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=not a.yes)
    where = "(species_variety = ? OR species_variety LIKE ?) AND COALESCE(bags_to_plant, 0) <> 0"
    args = (a.variety, a.variety + " — %")
    rows = con.execute("SELECT species_variety, row_type, planting_number, planting_id, bags_to_plant FROM plantings "
                       "WHERE " + where + " ORDER BY ord", args).fetchall()
    if not _variety_rows(con, a.variety):
        raise GardenError("No plantings for %r." % a.variety)
    for r in rows:
        out.info("  %-45s %-14s #%s %s bags %s -> 0" % r)
    if not rows:
        out.info("Nothing to do: no enabled rows for %s." % a.variety)
        return NOTHING
    if not a.yes or a.dry_run:
        out.info("Dry run: pass --yes to set %d row(s) to 0 bags." % len(rows))
        return OK
    out.detail("backup: %s" % db.backup(db.db_path(root), root, "before-disable"))
    with con:
        con.execute("UPDATE plantings SET bags_to_plant = 0 WHERE " + where, args)
    out.info("Disabled %d row(s)." % len(rows))
    return OK


def cmd_plant_cleanup(a, out):
    from . import plant
    from collections import Counter
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=not a.yes)
    remove, keep = plant.cleanup_plan(con)
    for p, _ in remove:
        out.detail("  - %-45s %-14s #%s %s" % (p["species_variety"], p["row_type"], p["planting_number"], p["planting_id"]))
    kept = Counter(w.split(":")[0] if not w.startswith("status") else w for _, w in keep)
    for p, w in keep:
        if w != "enabled":
            out.detail("  = %-45s %-14s #%s  %s" % (p["species_variety"], p["row_type"], p["planting_number"], w))
    out.info("%d row(s) would be removed, %d kept (%s)." % (len(remove), len(keep),
             ", ".join("%s: %d" % kv for kv in sorted(kept.items()))))
    if not remove:
        return NOTHING
    if not a.yes or a.dry_run:
        out.info("Dry run (-v lists the rows). Pass --yes to remove them; their inputs stay in the planting templates.")
        return OK
    out.info("backup: %s" % db.backup(db.db_path(root), root, "before-cleanup"))
    with con:
        plant.apply_cleanup(con, remove)
    out.info("Removed %d row(s). `garden plant enable VARIETY` brings plantings back." % len(remove))
    return OK


def cmd_plant_list(a, out):
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=True)
    where, args = [], []
    if a.enabled:
        where.append("COALESCE(bags_to_plant, 0) > 0")
    if a.draft:
        where.append("status = 'new'")
    if a.status:
        where.append("status = ?")
        args.append(a.status)
    if a.variety:
        where.append("(species_variety = ? OR species_variety LIKE ?)")
        args += [a.variety, a.variety + " — %"]
    rows = con.execute("SELECT species_variety, row_type, planting_number, planting_id, bags_to_plant, status, "
                       "planted_date_actual FROM plantings %s ORDER BY ord" % ("WHERE " + " AND ".join(where) if where else ""),
                       args).fetchall()
    w = csv.writer(sys.stdout, lineterminator="\n")
    w.writerow(["species_variety", "row_type", "n", "planting_id", "bags", "status", "planted"])
    for r in rows:
        w.writerow([textio.fmt(v) for v in r])
    out.info("%d row(s)" % len(rows)) if sys.stdout.isatty() else None
    return OK if rows else NOTHING


def cmd_plant_templates(a, out):
    from . import plant
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=True)
    if not a.crop:
        for crop, n in con.execute("SELECT crop, COUNT(*) FROM planting_templates GROUP BY crop ORDER BY MIN(ord)"):
            wins = plant.windows(con, crop)
            print("%-48s %3d row(s): %s" % (crop, n, ", ".join("%s/%s" % k for k in wins)))
        return OK
    crop = a.crop
    if not con.execute("SELECT 1 FROM planting_templates WHERE crop = ?", (crop,)).fetchone():
        crop, how = plant.resolve(con, a.crop)
        out.info("%s: using the %s." % (a.crop, how))
    for k, rows in plant.windows(con, crop).items():
        n, iv = plant.defaults(rows)
        print("%s   (default successions %d, interval %s)" % (plant.window_label(k, rows), n, iv))
        for r in rows:
            print("    #%s %-14s %-38s offset %+d" % (r["planting_number"], r["row_type"], r["planting_id"], r["offset_days"] or 0))
    return OK


def cmd_plant_status(a, out):
    import datetime as dt
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=a.dry_run)
    if a.set in schema.LEGACY_STATUS:
        raise GardenError("'%s' is no longer used: use direct-sown (sown in the bag) or transplanted" % a.set)
    if a.set not in schema.VALID_STATUS and a.set != "none":
        raise GardenError("status must be one of: %s, none" % ", ".join(schema.STATUS_ORDER))
    if a.date:
        try:
            dt.date.fromisoformat(a.date)
        except ValueError:
            raise GardenError("--date must be YYYY-MM-DD")
    where, args = ["planting_id = ?"], [a.planting]
    for col, v in (("row_type", a.row_type), ("planting_number", a.number)):
        if v is not None:
            where.append("%s = ?" % col)
            args.append(v)
    rows = con.execute("SELECT species_variety, row_type, planting_number, status FROM plantings WHERE %s ORDER BY ord"
                       % " AND ".join(where), args).fetchall()
    if not rows:
        raise GardenError("No planting %r%s. `garden plant list` shows planting ids." % (a.planting,
                          " with those filters" if len(where) > 1 else ""))
    st = None if a.set == "none" else a.set
    for r in rows:
        out.info("  %-45s %-14s #%s  status %s -> %s%s" % (r + (st, ", planted %s" % a.date if a.date else "")))
    if a.dry_run:
        return OK
    with con:
        con.execute("UPDATE plantings SET status = ?%s WHERE %s" % (", planted_date_actual = ?" if a.date else "",
                    " AND ".join(where)), [st] + ([a.date] if a.date else []) + args)
    return OK


# ---------------------------------------------------------------- parser
def _global_opts(p, top):
    d = None if top else argparse.SUPPRESS
    p.add_argument("--data-dir", metavar="DIR", default=d, help="data root (default ./data; env GARDEN_HOME)")
    p.add_argument("--dry-run", action="store_true", default=False if top else d, help="show what would change; write nothing")
    p.add_argument("-y", "--yes", action="store_true", default=False if top else d, help="apply without prompting")
    p.add_argument("-v", "--verbose", action="store_true", default=False if top else d)
    p.add_argument("-q", "--quiet", action="store_true", default=False if top else d)
    p.add_argument("--no-color", action="store_true", default=False if top else d, help="plain output (output is plain already)")


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    _global_opts(common, top=False)
    p = argparse.ArgumentParser(prog="garden", description="Plan a grow-bag or in-ground garden. See Usage.md.")
    from .version import describe
    p.add_argument("--version", action="version", version="garden " + describe())
    _global_opts(p, top=True)
    tg = p.add_subparsers(dest="target", metavar="TARGET")
    tg.required = True

    d = tg.add_parser("data", parents=[common], help="the database and its text form")
    ds = d.add_subparsers(dest="sub", metavar="SUBCOMMAND")
    ds.required = True
    s = ds.add_parser("dump", parents=[common], help="write sorted CSV/JSON text from the database")
    s.add_argument("--check", action="store_true", help="exit 4 if the text is stale; write nothing")
    s.set_defaults(func=cmd_dump)
    s = ds.add_parser("load", parents=[common], help="rebuild garden.sqlite from the text")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--replace", action="store_true", help="rebuild from scratch (default)")
    g.add_argument("--merge", action="store_true", help="upsert the text into the existing database; text wins")
    s.set_defaults(func=cmd_load)
    s = ds.add_parser("migrate", parents=[common], help="apply schema migrations (backs up first)")
    s.set_defaults(func=cmd_migrate)
    s = ds.add_parser("check", parents=[common], help="integrity checks; exit 4 on errors")
    s.set_defaults(func=cmd_check)
    s = ds.add_parser("import-ods", parents=[common], help="import a garden_plan .ods workbook")
    s.add_argument("file", metavar="FILE")
    s.set_defaults(func=cmd_import)
    s = ds.add_parser("schema", parents=[common], help="print the schema")
    s.set_defaults(func=cmd_schema)
    s = ds.add_parser("sql", parents=[common], help="read-only SQL query, CSV output")
    s.add_argument("query", metavar="SQL")
    s.set_defaults(func=cmd_sql)

    sh = tg.add_parser("sheet", parents=[common], help="the workbook you plan in")
    ss = sh.add_subparsers(dest="sub", metavar="SUBCOMMAND")
    ss.required = True
    s = ss.add_parser("template", parents=[common], help="make the workbook template from a garden_plan .ods")
    s.add_argument("file", metavar="WORKBOOK")
    s.add_argument("-o", "--output", metavar="FILE", help="default DATA/templates/workbook.ods")
    s.set_defaults(func=cmd_sheet_template)
    s = ss.add_parser("build", parents=[common], help="generate the workbook from the database")
    s.add_argument("-o", "--output", metavar="FILE", help="default DATA/local/out/garden_plan_YEAR.ods")
    s.add_argument("--template", metavar="FILE", help="default DATA/templates/workbook.ods")
    s.add_argument("--force", action="store_true", help="overwrite even if the sheet has edits not yet pulled")
    s.set_defaults(func=cmd_sheet_build)
    s = ss.add_parser("pull", parents=[common], help="bring your edits in the workbook back into the database")
    s.add_argument("file", metavar="FILE", nargs="?")
    s.add_argument("--force", action="store_true", help="pull even if the database changed after the build")
    s.set_defaults(func=cmd_sheet_pull, output=None)
    s = ss.add_parser("status", parents=[common], help="edits in the workbook not yet pulled")
    s.add_argument("file", metavar="FILE", nargs="?")
    s.set_defaults(func=cmd_sheet_status, output=None)
    s = ss.add_parser("open", parents=[common], help="open the workbook in LibreOffice")
    s.add_argument("file", metavar="FILE", nargs="?")
    s.set_defaults(func=cmd_sheet_open, output=None)

    pl = tg.add_parser("plant", parents=[common], help="decide what is in the plan")
    ps = pl.add_subparsers(dest="sub", metavar="SUBCOMMAND")
    ps.required = True
    s = ps.add_parser("enable", parents=[common], help="add a variety's plantings from the planting templates")
    s.add_argument("variety", metavar="VARIETY", help="a name from the varieties table, e.g. \"Arugula 'Wild Rocket'\"")
    s.add_argument("--window", metavar="ANCHOR", help="e.g. LSF27 or FFF27")
    s.add_argument("--start-method", metavar="METHOD", help="direct, transplant, ... (when a window has several)")
    s.add_argument("--successions", type=int, metavar="N")
    s.add_argument("--interval", type=int, metavar="DAYS")
    s.add_argument("--bags", type=float, metavar="N", help="pre-commit growing units (default 0)")
    s.set_defaults(func=cmd_plant_enable)
    s = ps.add_parser("disable", parents=[common], help="set a variety's rows to 0 bags (dry run without --yes)")
    s.add_argument("variety", metavar="VARIETY")
    s.set_defaults(func=cmd_plant_disable)
    s = ps.add_parser("cleanup", parents=[common], help="remove un-enabled rows (dry run without --yes)")
    s.set_defaults(func=cmd_plant_cleanup)
    s = ps.add_parser("list", parents=[common], help="list plantings (CSV)")
    s.add_argument("--enabled", action="store_true")
    s.add_argument("--draft", action="store_true", help="rows with status new")
    s.add_argument("--status", metavar="S")
    s.add_argument("--variety", metavar="VARIETY")
    s.set_defaults(func=cmd_plant_list)
    s = ps.add_parser("templates", parents=[common], help="planting templates, per crop")
    s.add_argument("crop", metavar="CROP", nargs="?")
    s.set_defaults(func=cmd_plant_templates)
    s = ps.add_parser("status", parents=[common], help="record progress: planned, seeded, transplanted, direct-sown, harvesting, done")
    s.add_argument("planting", metavar="PLANTING_ID")
    s.add_argument("--set", required=True, metavar="STATUS")
    s.add_argument("--date", metavar="YYYY-MM-DD", help="planted_date_actual")
    s.add_argument("--row-type", metavar="TYPE", help="only this row of a pair, e.g. 'start indoors'")
    s.add_argument("--number", type=int, metavar="N", help="only this planting_number")
    s.set_defaults(func=cmd_plant_status)

    for t in PLANNED:
        x = tg.add_parser(t, parents=[common], help="(planned)", add_help=True)
        x.add_argument("rest", nargs=argparse.REMAINDER)
        x.set_defaults(func=lambda a, out: (out.err("garden %s: planned, not built yet (see Usage.md)." % a.target), ERROR)[1])
    return p


def main(argv=None):
    p = build_parser()
    try:
        a = p.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else USAGE
    out = Out(a)
    try:
        return _run(a, out)
    finally:
        db.close_all()


def _run(a, out):
    try:
        return a.func(a, out)
    except GardenError as e:
        out.err("garden: " + str(e))
        return ERROR
    except KeyboardInterrupt:
        out.err("interrupted")
        return ERROR
    except BrokenPipeError:            # e.g. `garden plant list | head`
        try:
            sys.stdout = open(os.devnull, "w")
        except OSError:
            pass
        return OK
