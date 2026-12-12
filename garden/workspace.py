"""Create a garden (workspace): the logic behind `garden init`, importable without the CLI (#9, #25).

A garden is a folder holding garden.toml and a data folder (default data/) with the repository's layout. Creating one:
  1. copies the shipped reference data (crops, seeds, templates, manifest.json) into its data folder; files that are
     already there are kept, never overwritten;
  2. builds the database from that data, with Settings for your plan year and no plantings;
  3. writes the text dump;
  4. writes garden.toml with your answers (config.KEYS), last, so a failed init can be run again;
  5. remembers the garden as your default (unless asked not to).

Plan years: the shipped templates and Settings are written for 2027. Anchors are named by kind and two-digit year
(NOW26, LSF27, FFF27, LSF28); for another plan year every name and date moves by the year offset, and
`garden plant enable` translates template anchors the same way (plant.year_delta)."""
import datetime as dt
import os, re, shutil
from . import config, db, paths, schema, textio
from .db import GardenError

ANCHOR = re.compile(r"^(NOW|LSF|FFF)(\d\d)$")
SHIPPED = ["crops", "seeds", "templates", textio.MANIFEST]
STALL = re.compile(r"^winter\d+_stall_(start|end)$")


def default_year(today=None):
    """The season to plan: next year from July on, else this year."""
    today = today or dt.date.today()
    return today.year + 1 if today.month >= 7 else today.year


def shift_year(d, years):
    """The same day `years` later (Feb 29 -> Feb 28)."""
    try:
        return d.replace(year=d.year + years)
    except ValueError:
        return d.replace(year=d.year + years, day=28)


def mmdd_date(year, mmdd):
    return dt.date(year, int(mmdd[:2]), int(mmdd[3:]))


def base_year(settings_rows):
    """The plan year a Settings table is written for: the year of its first LSF anchor."""
    ys = [2000 + int(m.group(2)) for r in settings_rows for m in [ANCHOR.match(str(r.get("a") or ""))]
          if m and m.group(1) == "LSF"]
    if not ys:
        raise GardenError("the Settings template has no LSF anchor")
    return min(ys)


def _shift_text(text, years):
    """Move the years in a help text by `years`: 20xx, and season ranges like 2026-27 (not dates like 2026-11-28)."""
    if not text or not years:
        return text

    def sub(m):
        y = int(m.group(1)) + years
        if m.group(2) and int(m.group(2)) == (int(m.group(1)) + 1) % 100:      # a season range, e.g. 2026-27
            return "%d-%02d" % (y, (y + 1) % 100)
        return str(y) + (m.group(0)[4:] if m.group(2) else "")
    return re.sub(r"\b(20\d\d)(?:-(\d\d)\b(?!-\d))?", sub, str(text))


def week_starts(now):
    """(Weekly A5, Budget A32): the Monday on or before the plan start, and the Monday after it."""
    weekly = now - dt.timedelta(days=now.weekday())
    return weekly, weekly + dt.timedelta(days=7)


def plan_settings(rows, year, start, last_spring_frost, first_fall_frost, latitude=33.5):
    """Settings rows (dicts line, a, b, c, formula_cols) for `year`, from the template rows of another year.

    Anchors: NOW<y-1> = start, LSF<y> and LSF<y+1> = last spring frost, FFF<y> = first fall frost; winter stall
    dates and every year in the help texts move by the year offset; everything else is kept."""
    delta = year - base_year(rows)
    out = []
    for r in rows:
        r = dict(r)
        a = str(r.get("a") or "")
        m = ANCHOR.match(a)
        if m:
            kind, yy = m.group(1), int(m.group(2)) + delta
            r["a"] = "%s%02d" % (kind, yy % 100)
            y = 2000 + yy
            if kind == "NOW":
                r["b"] = start.isoformat()
                r["c"] = "Start of plan (%s). Winter plantings anchor here." % start.isoformat()
            else:
                d = mmdd_date(y, last_spring_frost if kind == "LSF" else first_fall_frost)
                r["b"] = d.isoformat()
                r["c"] = "Estimated %s frost, %d (from garden.toml; edit for your yard)" % (
                    "last spring" if kind == "LSF" else "first fall", y)
        elif STALL.match(a) and r.get("b"):
            r["b"] = shift_year(dt.date.fromisoformat(str(r["b"])), delta).isoformat()
            r["c"] = _shift_text(r.get("c"), delta)
            if abs(latitude - 33.5) > 2 and r["c"] and "latitude" not in r["c"]:
                r["c"] += " (Estimate for latitude 33.5; yours is %s: adjust.)" % latitude
        else:
            r["c"] = _shift_text(r.get("c"), delta) if isinstance(r.get("c"), str) else r.get("c")
        out.append(r)
    return out


def default_start(year, base_rows, today=None):
    """Plan start: today, unless today is outside the planning season for `year`; then the template's start moved."""
    today = today or dt.date.today()
    delta = year - base_year(base_rows)
    tmpl = next((dt.date.fromisoformat(str(r["b"])) for r in base_rows
                 if ANCHOR.match(str(r.get("a") or "")) and str(r["a"]).startswith("NOW")), None)
    shifted = shift_year(tmpl, delta) if tmpl else dt.date(year - 1, 11, 28)
    lsf = dt.date(year, 3, 1)
    return today if shifted <= today < lsf else shifted


def read_settings_template(src_data):
    p = os.path.join(src_data, "templates", "settings.csv")
    if not os.path.exists(p):
        raise GardenError("no Settings template at %s" % p)
    import csv
    with open(p, newline="", encoding="utf-8") as f:
        return [{k: textio.coerce(k, v) for k, v in r.items()} for r in csv.DictReader(f)]


SITE_COMMENT = ("Your site. For a US postal code, `garden config zone` looks up zone, latitude and frost dates.\n"
                "frost_probability: 50 = median date; 30 = the Old Farmer's Almanac's threshold (default); "
                "10 = most cautious.")


def create(target, answers, source=None, set_default=True, start=None, today=None):
    """Make a garden in `target`. answers: {dotted config key: value} (validated). Returns a summary dict.

    Refuses when target already holds garden.toml. Existing files in its data folder are kept."""
    target = os.path.abspath(os.path.expanduser(target))
    toml = os.path.join(target, paths.CONFIG_NAME)
    if os.path.exists(toml):
        raise GardenError("%s is already a garden (garden.toml exists); `garden config` changes its settings" % target)
    source = source or paths.shipped_data()
    cfg = config.defaults()
    for k, v in answers.items():
        config.set_(cfg, k, config.convert(k, v))
    year = config.get(cfg, "plan.year") or default_year(today)
    config.set_(cfg, "plan.year", year)
    config.set_(cfg, "paths.code", paths.code_root())
    data = os.path.normpath(os.path.join(target, config.get(cfg, "paths.data") or "data"))

    base = read_settings_template(source)
    start = start or default_start(year, base, today)
    settings = plan_settings(base, year, start, config.get(cfg, "site.last_spring_frost"),
                             config.get(cfg, "site.first_fall_frost"), config.get(cfg, "site.latitude"))

    # 1. shipped data, never overwriting
    copied, kept = [], []
    os.makedirs(data, exist_ok=True)
    for name in SHIPPED:
        src = os.path.join(source, name)
        if not os.path.exists(src):
            continue
        for dirpath, _, files in os.walk(src) if os.path.isdir(src) else [(os.path.dirname(src), [], [name])]:
            for f in files:
                s = os.path.join(dirpath, f)
                rel = os.path.relpath(s, source)
                d = os.path.join(data, rel)
                if os.path.exists(d):
                    kept.append(rel)
                    continue
                os.makedirs(os.path.dirname(d), exist_ok=True)
                shutil.copy2(s, d)
                copied.append(rel)

    # 2. database: shared data from the text, then this year's Settings; no plantings
    if os.path.exists(db.db_path(data)):
        db_note = "kept the existing database %s" % db.db_path(data)
    else:
        from .dataops import read_text
        texts, _ = read_text(data)
        con, tmp = db.new_db_file(data)
        for name, (cols, rows) in texts.items():
            if name in ("settings", "sheet_inputs", "plantings", "local_data"):
                continue
            db.insert(con, name, rows, cols)
        db.insert(con, "settings", [tuple(textio.normalise(c, r.get(c)) for c in schema.SETTING_COLS) for r in settings],
                  schema.SETTING_COLS)
        weekly, budget = week_starts(start)
        db.insert(con, "sheet_inputs", [("Weekly", "A5", "week_start", weekly.isoformat()),
                                        ("Budget", "A32", "week_start", budget.isoformat())], schema.SHEET_INPUT_COLS)
        con.execute("INSERT INTO meta VALUES ('created_by_init', ?)", ((today or dt.date.today()).isoformat(),))
        db.install_db_file(con, tmp, data)
        # 3. text dump
        con = db.connect(data, readonly=True)
        for rel, text in textio.render_all(con).items():
            textio.write_if_changed(os.path.join(data, rel), text)
        con.close()
        db_note = "built %s (plan year %d, no plantings)" % (db.db_path(data), year)

    # 4. garden.toml last: a failed init leaves no garden.toml, so it can simply be run again
    from .version import describe
    config.write(toml, {"garden": {"format": config.FORMAT, "created": (today or dt.date.today()).isoformat(),
                                   "created_by": "garden " + describe()}, **cfg},
                 comments={"site": SITE_COMMENT,
                           "paths": "data: the data folder, relative to this file. code: the program that made it."})

    default = None
    uc = paths.user_config_file()
    try:
        cur = config.read(uc) if os.path.exists(uc) else {}
    except ValueError:
        cur = {}
    gardens = cur.setdefault("gardens", {})                # every garden made goes in your list (#211)
    listed_as = paths.garden_slug(config.get(cfg, "garden.name") or os.path.basename(target))
    if gardens.get(listed_as) not in (None, target):
        listed_as = paths.garden_slug(os.path.basename(os.path.dirname(target)) + "_" + os.path.basename(target))
    gardens[listed_as] = target
    if set_default:
        cur.setdefault("default", {})["workspace"] = target
        default = uc
    config.write(uc, cur)
    return {"garden": target, "garden_toml": toml, "data": data, "year": year, "start": start.isoformat(),
            "anchors": [(r["a"], r["b"]) for r in settings if ANCHOR.match(str(r.get("a") or ""))],
            "copied": len(copied), "kept": kept, "database": db_note, "default_file": default}
