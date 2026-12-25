"""The garden JSON API (#101): the endpoints every client uses, served by `garden serve` under /api/v1/.

Each route is a plain function `handler(data_folder, query, body) -> data` built on the same importable endpoints as
the CLI (#52): plant_list.list_plantings, plant.enable_plan, plant.disable_variety, plant.set_status,
shop.shopping_for_garden, doctor.diagnose. `handle(method, path, data_folder, query, body)` picks the route and
turns the result into (status, JSON-ready data): a GardenError is a 400 with its message, an unknown path a 404.

Nothing prompts. A change that the CLI would confirm is made only with "confirm": true in the body; without it the
reply says what would change (as --dry-run does). Each request opens the database and closes it again, with short
transactions, so the CLI or another client can use the garden at the same time.
"""
import dataclasses
import datetime
import re

import os
import tempfile

from . import (cal, codes, db, doctor, feedback, history, journal_window, library_view, plant_bulk, window_geometry, model, paths, plan_by_week, plant, plant_bags, plant_list, report_window, seed,
               shop, window_gardens)
from .db import GardenError

API_PREFIX = "/api/v1"

ROUTES = []          # (method, compiled path pattern, handler, summary)


def route(method, path, summary, window=False):
    """Register a handler. {name} in the path is passed to the handler in query["path"][name].

    window=True: the handler chooses or makes the garden the window shows (#352), so it gets the WindowGarden in place
    of a data folder, and works before any garden exists."""
    pattern = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", path) + "$")

    def register(handler):
        handler.uses_window = window
        ROUTES.append((method, path, pattern, handler, summary))
        return handler
    return register


class NotFound(Exception):
    pass


# ================================================================================================ dispatch
def handle(method, path, data_folder, query=None, body=None, window=None):
    """(HTTP status, JSON-ready data) for one request. window: the WindowGarden of `garden serve` and the desktop app
    (#352); its garden is the one a request works on. Without one, data_folder is."""
    window = window or window_gardens.WindowGarden(data_folder)
    if not path.startswith(API_PREFIX):
        return 404, {"error": "not an API path"}
    local_path = path[len(API_PREFIX):] or "/"

    for route_method, _, pattern, handler, _ in ROUTES:
        match = pattern.match(local_path)
        if not match:
            continue
        if route_method != method:
            continue
        arguments = dict(query or {})
        arguments["path"] = {name: unquote(value) for name, value in match.groupdict().items()}
        changing = method in CHANGING_METHODS and not local_path.startswith(KEEPS_ITS_OWN_HISTORY)
        garden_folder = window.data_folder
        before = fingerprint_before_change(garden_folder) if changing else None
        try:
            if handler.uses_window:
                answer = to_json_ready(handler(window, arguments, body or {}))
            else:
                answer = to_json_ready(handler(window.require(), arguments, body or {}))
            if changing and window.data_folder == garden_folder:
                snapshot_after_change(garden_folder, before, "window: %s %s" % (method, local_path))
            return 200, answer
        except NotFound as missing:
            return 404, {"error": str(missing)}
        except GardenError as problem:
            return 400, {"error": str(problem)}

    allowed = [route_method for route_method, _, pattern, _, _ in ROUTES if pattern.match(local_path)]
    if allowed:
        return 405, {"error": "use %s for %s" % (" or ".join(allowed), path)}
    return 404, {"error": "no API route %s" % path}


CHANGING_METHODS = ("POST", "PATCH")
KEEPS_ITS_OWN_HISTORY = "/history"


def fingerprint_before_change(garden_folder):
    """The database's fingerprint before a request, to tell afterwards whether it changed the plan. As before a
    command (cli.history_before), the first change is preceded by a snapshot of the plan as it was, so it can be
    undone too."""
    if not garden_folder:
        return None
    from . import history
    try:
        history.ensure_baseline(garden_folder)
        history.save_if_due(garden_folder)
        return history.database_fingerprint(garden_folder)
    except Exception:
        return None


def snapshot_after_change(garden_folder, before, request_line):
    """A change made in the window is kept in the plan's history as a command's would be, so History lists it and
    Restore can bring the plan back before it (#356; @hesco, in chat, 2026-12-24 06:50). Its failure never undoes the
    change (rule 9): the change is made, and the snapshot is left for the next one."""
    if not garden_folder:
        return
    from . import history
    try:
        history.after_command(garden_folder, before, request_line, QuietOutput())
    except Exception:
        pass


class QuietOutput:
    """Where history's one-time notes go when the window, not a terminal, made the change."""

    def info(self, text):
        pass


def unquote(text):
    from urllib.parse import unquote as url_unquote
    return url_unquote(text)


def to_json_ready(value):
    """Dates as ISO text, dataclasses as dicts, tuples as lists: what json.dumps can write."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return to_json_ready(dataclasses.asdict(value))
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): to_json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json_ready(item) for item in value]
    return value


def flag(query, name):
    return str(query.get(name, "")).lower() in ("1", "true", "yes")


def required(body, name):
    if body.get(name) in (None, ""):
        raise GardenError("%r is required" % name)
    return body[name]


# ================================================================================================ reading
# ================================================================================================ gardens (#352)
@route("GET", "/gardens", "Your gardens (garden gardens list), each saying whether the window shows it.", window=True)
def get_gardens(window, query, body):
    return window_gardens.gardens_for_window(window)


@route("GET", "/gardens/name", "Whether a new garden can take a name (query: name), why not, and a free name to suggest.",
       window=True)
def check_garden_name(window, query, body):
    return window_gardens.name_check(query.get("name"))


@route("POST", "/gardens/save-as", "Save As (Ctrl-Shift-S, #482): copy the garden shown, plan and all, to a new garden "
                                   "called name, make it the default and show it. Body: name.", window=True)
def save_garden_as(window, query, body):
    return window_gardens.save_as(window, required(body or {}, "name"))


@route("POST", "/history/save", "Ctrl-S in the window (#482): keep a snapshot of the plan now, noted as saved from the "
                                "window. Returns the snapshot, or id null when nothing changed since the last one.")
def save_from_window(data_folder, query, body):
    note = (body or {}).get("note")
    if note:
        return keep_snapshot(data_folder, note, keep_unchanged=True)

    # Ctrl-S's own words don't make a snapshot of an unchanged plan: it says nothing changed instead (#482).
    return keep_snapshot(data_folder, "saved from the window", keep_unchanged=False)


@route("GET", "/window/geometry", "The desktop window's size and place when it last closed cleanly, and whether that "
                                  "screen is connected now: {recorded: null} when none is recorded.", window=True)
def get_window_geometry(window, query, body):
    return window_geometry.offer()


@route("PUT", "/window/geometry", "Record the desktop window's size and place as it closes (#483). Body: x, y, width, "
                                  "height (physical pixels), maximized, screen.", window=True)
def put_window_geometry(window, query, body):
    return window_geometry.record(body or {})


@route("POST", "/window/profiles", "Name the last recorded size and place as a window profile (desk-home, laptop). "
                                   "Body: name. A name already used is updated.", window=True)
def name_window_profile(window, query, body):
    return window_geometry.name_profile((body or {}).get("name"))


@route("DELETE", "/window/profiles/{name}", "Forget a named window profile.", window=True)
def forget_window_profile(window, query, body):
    return window_geometry.forget_profile(query["path"]["name"])


@route("PUT", "/window/screens", "The screens connected now, as the desktop window reports them when it starts. Body: "
                                 "screens ([{name}]).", window=True)
def put_window_screens(window, query, body):
    return {"screens": window_geometry.note_screens((body or {}).get("screens"))}


@route("POST", "/tour/start", "Take the tour on a sample garden: when the window shows your own, switch to a sample "
                             "(#459). Returns switched, from (the garden to come back to) and to.", window=True)
def start_tour(window, query, body):
    return window_gardens.tour_start(window)


@route("GET", "/tour/offer", "Whether to offer the tour at the top of the page: once per computer, when the window "
                             "shows a garden made before it first opened (#546). Returns offer.", window=True)
def get_tour_offer(window, query, body):
    return {"offer": window_gardens.tour_offer_due(window)}


@route("POST", "/tour/offer", "No thanks to the tour's offer: it is not made again on this computer (#546). Take the "
                              "tour (POST /tour/start) counts as an answer too. Returns offer.", window=True)
def decline_tour_offer(window, query, body):
    window_gardens.tour_offered()
    return {"offer": False}


@route("POST", "/tour/end", "After the tour, show the garden it started from. Body: back_to (its name).", window=True)
def end_tour(window, query, body):
    return window_gardens.tour_end(window, (body or {}).get("back_to"))


@route("GET", "/gardens/samples", "The sample gardens to start from: kind, title, what each is for.", window=True)
def get_samples(window, query, body):
    return window_gardens.samples_offered()


@route("GET", "/gardens/questions", "garden init's questions, with their suggested defaults. Query: any answers "
                                    "given so far (site.postal_code suggests the frost dates).", window=True)
def get_questions(window, query, body):
    return window_gardens.questions({key: value for key, value in query.items() if key != "path"})


@route("POST", "/gardens/sample", "Start from a sample garden (garden gardens sample) and show it. Body: kind.",
       window=True)
def start_sample(window, query, body):
    return window_gardens.start_from_sample(window, required(body, "kind"))


@route("POST", "/gardens", "Make a garden of your own (garden init), the default, and show it. Body: optional "
                           "answers ({key: value}, as /gardens/questions lists them), name.", window=True)
def make_garden(window, query, body):
    return window_gardens.make_own_garden(window, body.get("answers"), body.get("name"))


@route("POST", "/gardens/{name}/open", "Show the garden called name in the window. Body: default: true to make it "
                                       "the default too.", window=True)
def open_garden(window, query, body):
    return window_gardens.open_garden(window, query["path"]["name"], make_default=bool(body.get("default")))


@route("GET", "/plantings", "Plantings in plan order. Query: enabled, draft, dates (1 = yes), status, variety.")
def get_plantings(data_folder, query, body):
    connection = db.connect(data_folder, readonly=not flag(query, "dates"))
    try:
        return plant_list.list_plantings(connection, enabled=flag(query, "enabled"), draft=flag(query, "draft"),
                                         status=query.get("status"), variety=query.get("variety"),
                                         dates=flag(query, "dates"))
    finally:
        connection.close()


@route("GET", "/plan", "What the plan feeds and when: the enabled plantings with their dates, the harvest by week "
                      "(perennials and annuals apart, bags in use) and the budget; estimates marked (#354).")
def get_plan(data_folder, query, body):
    return plan_by_week.plan_view(data_folder)


@route("GET", "/gaps", "The hungry and lean weeks, each with the plantings that would fill them (garden plant gaps). "
                      "Optional query: need_lb_per_week.")
def get_gaps(data_folder, query, body):
    need = query.get("need_lb_per_week")
    return plan_by_week.gaps_view(data_folder, need_lb_per_week=float(need) if need else None)


@route("PATCH", "/settings/hunger-threshold", "Set the household's weekly need in pounds (growing.need_lb_per_week), the "
                                           "line under which a week is lean; 0 clears it, back to half the average "
                                           "harvest week. Body: need_lb_per_week.")
def patch_hunger_threshold(data_folder, query, body):
    saved = plan_by_week.set_hunger_threshold(data_folder, required(body, "need_lb_per_week"))
    return plan_by_week.hunger_threshold(plan_by_week.gaps_view(data_folder)) | {"saved": saved}


@route("GET", "/shop", "What to buy for the plan: bags by best size, soil, seed, plants, totals (garden shop).")
def get_shop(data_folder, query, body):
    return shop.shopping_for_garden(data_folder)


@route("GET", "/upgrade/check", "Is there a newer version of garden (garden upgrade check, #151)? Never fails for want "
                                "of a network: checked is false, with a note, when it couldn't check. Returns kind, "
                                "current, checked, latest, newer, notes, note.", window=True)
def check_for_upgrade(window, query, body):
    from . import upgrade
    found = upgrade.check(notes=True)
    upgrade.save_answer(found)
    return found


@route("GET", "/doctor", "The installation and the data, as findings (garden doctor --quick).")
def get_doctor(data_folder, query, body):
    return [dataclasses.asdict(finding) if dataclasses.is_dataclass(finding) else finding
            for finding in doctor.diagnose(data_folder, quick=True)]


@route("GET", "/varieties", "Every variety and its facts.")
def get_varieties(data_folder, query, body):
    connection = db.connect(data_folder, readonly=True)
    try:
        cursor = connection.execute("SELECT * FROM varieties ORDER BY ord")
        names = [column[0] for column in cursor.description]
        return [{name: value for name, value in zip(names, values) if name != "ord"} for values in cursor]
    finally:
        connection.close()


@route("GET", "/windows/{variety}", "The planting windows a variety can be enabled in (garden plant templates).")
def get_windows(data_folder, query, body):
    variety = query["path"]["variety"]
    connection = db.connect(data_folder, readonly=True)
    try:
        crop, how = plant.resolve(connection, variety, paths.crop_reference(data_folder))
        windows = plant.windows(connection, crop, plant.year_delta(connection))
    finally:
        connection.close()
    return {"variety": variety, "templates_from": crop, "how": how,
            "windows": [{"anchor": anchor, "start_method": start_method, "label": plant.window_label(key, rows),
                         "default_successions": plant.defaults(rows)[0], "default_interval_days": plant.defaults(rows)[1]}
                        for key, rows in windows.items() for anchor, start_method in [key]]}


# ================================================================================================ changing the plan
@route("POST", "/plantings/enable", "Add a variety's plantings from its templates (garden plant enable). Body: "
                                    "variety; optional window, start_method, successions, interval_days, bags; "
                                    "confirm: true to apply. Plantings already in the plan get the bags given.")
def enable_variety(data_folder, query, body):
    variety = required(body, "variety")
    connection = db.connect(data_folder)
    try:
        crop, _ = plant.resolve(connection, variety, paths.crop_reference(data_folder))
        windows = plant.windows(connection, crop, plant.year_delta(connection))
        window_key = plant.matching_windows(windows, body.get("window"), body.get("start_method"))[0]
        default_successions, default_interval = plant.defaults(windows[window_key])
        successions = int(body.get("successions") or default_successions)
        interval = int(body.get("interval_days") or default_interval or 14)
        bags = body.get("bags") or 0

        planned, to_add = plant.enable_plan(connection, variety, crop, window_key, windows[window_key], successions,
                                            interval, bags)
        already_in_plan = [row for row in planned if row not in to_add]
        bags_to_change = plantings_with_other_bags(connection, already_in_plan, bags) if bags else []

        applied = bool(body.get("confirm")) and bool(to_add or bags_to_change)
        if applied:
            db.backup(db.db_path(data_folder), data_folder, "before-enable")
            with connection:
                plant.insert_rows(connection, variety, crop, to_add)
            for planting in bags_to_change:
                plant_bags.set_bags(connection, planting["planting_id"], float(bags), planting["planting_number"])
            model.refresh(connection)
    finally:
        connection.close()
    return {"applied": applied, "window": list(window_key), "added": to_add, "already_in_plan": already_in_plan,
            "bags_set": bags_to_change, "bags": bags}


def plantings_with_other_bags(connection, rows, bags):
    """The plantings among `rows` already in the plan with a number of bags other than `bags`: adding a planting
    that's there sets its bags (rule 9: never "nothing to add")."""
    changing = []
    for planting_id, planting_number in sorted({(row["planting_id"], row["planting_number"]) for row in rows}):
        present = connection.execute("SELECT MAX(COALESCE(bags_to_plant, 0)) FROM plantings "
                                     "WHERE planting_id = ? AND planting_number = ?",
                                     (planting_id, planting_number)).fetchone()[0]
        if float(present or 0) != float(bags):
            changing.append({"planting_id": planting_id, "planting_number": planting_number,
                             "bags_before": present or 0})
    return changing


@route("POST", "/plantings/disable", "Set every row of a variety to 0 bags (garden plant disable). Body: variety; "
                                     "confirm: true to apply.")
def disable_variety(data_folder, query, body):
    variety = required(body, "variety")
    connection = db.connect(data_folder)
    try:
        if not body.get("confirm"):
            rows = plant.enabled_rows(connection, variety)
            return {"applied": False, "would_disable": [list(row) for row in rows]}
        rows = plant.disable_variety(connection, variety)
    finally:
        connection.close()
    return {"applied": True, "disabled": [list(row) for row in rows]}


@route("GET", "/find", "Varieties and plantings by a few letters of their name, or a short code, best first "
                      "(garden find). Query: q; optional kind (variety or planting), in_plan (1), limit.")
def find(data_folder, query, body):
    text = query.get("q") or ""
    connection = db.connect(data_folder)
    try:
        found = codes.search(connection, text, query.get("kind") or None)
    finally:
        connection.close()

    if flag(query, "in_plan"):
        found = [match for match in found if match["in_plan"]]
    found = codes.best_first(found, text)
    limit = int(query.get("limit") or 0)
    return found[:limit] if limit > 0 else found


@route("POST", "/plantings/bulk", "Act on several plantings at once (#479). Body: action (resize, disable or remove), "
                                  "plantings ([{planting_id, planting_number}]), bags (for resize). Disable sets 0 "
                                  "bags; remove takes the rows out of the plan. History keeps a snapshot first.")
def bulk_plantings(data_folder, query, body):
    body = body or {}
    return plant_bulk.apply(data_folder, required(body, "action"), body.get("plantings"), body.get("bags"))


@route("GET", "/find/plantings/{variety}", "The plantings recommended for a variety, each with its code, when it "
                                          "goes in (in words) and its bags in the plan: the finder's Add opens these.")
def get_variety_plantings(data_folder, query, body):
    connection = db.connect(data_folder, readonly=True)
    try:
        variety = codes.resolve(connection, "variety", query["path"]["variety"])
        return plant_bags.variety_plantings(connection, paths.crop_reference(data_folder), variety)
    finally:
        connection.close()


@route("GET", "/gaps/runs/{index}/candidates", "Every planting in the plan that would harvest in one hungry or lean run "
                                              "of GET /gaps (its index, from 0), without the window's limit of four (#354).")
def get_run_candidates(data_folder, query, body):
    runs = plan_by_week.gaps_view(data_folder, include_growing=True)["runs"]
    try:
        run = runs[int(query["path"]["index"])]
    except (ValueError, IndexError):
        raise GardenError("no hungry or lean run %s: there are %d" % (query["path"]["index"], len(runs)))

    return {"first_week": run.first_week.isoformat(), "weeks": run.weeks, "kind": run.kind,
            "candidates": [plan_by_week.candidate_view(candidate) for candidate in run.candidates]}


@route("POST", "/plantings/bags", "Set the bags of several plantings already in the plan at once, one after another "
                                  "on one connection, after one backup (#354: Add all these bags). Body: plantings "
                                  "([{planting_id, bags}]).")
def set_many_planting_bags(data_folder, query, body):
    changes = [(item["planting_id"], item["bags"]) for item in (body or {}).get("plantings") or []]
    if not changes:
        raise GardenError("no plantings given: send plantings, a list of {planting_id, bags}")

    connection = db.connect(data_folder)
    try:
        db.backup(db.db_path(data_folder), data_folder, "before-bags")
        changes = [(codes.resolve(connection, "planting", planting_id), bags) for planting_id, bags in changes]
        changed = plant_bags.set_many(connection, changes)
        model.refresh(connection)
    finally:
        connection.close()

    return {"set": [{"planting_id": planting_id, "bags": bags} for planting_id, bags in dict(changes).items()],
            "rows_changed": sum(len(before) for _, before in changed)}


@route("PATCH", "/plantings/{planting_id}/bags", "Set a planting's bags (garden plant bags); 0 disables it. Body: "
                                                 "bags; optional planting_number; variety, to add a window's planting "
                                                 "not yet in the plan. planting_id may be its short code.")
def set_planting_bags(data_folder, query, body):
    try:
        bags = float(required(body, "bags"))
    except (TypeError, ValueError):
        raise GardenError("bags must be a number, 0 or more")

    connection = db.connect(data_folder)
    try:
        planting_id = codes.resolve(connection, "planting", query["path"]["planting_id"])
        db.backup(db.db_path(data_folder), data_folder, "before-bags")
        in_plan = connection.execute("SELECT 1 FROM plantings WHERE planting_id = ? LIMIT 1", (planting_id,)).fetchone()
        if not in_plan and bags > 0:
            # a window's planting the finder offered, not yet in the plan: add it with these bags (rule 9)
            plant_bags.add_from_window(connection, paths.crop_reference(data_folder), planting_id,
                                       body.get("variety"), bags)
            codes.ensure(connection)
        if not in_plan and bags <= 0:
            return {"planting_id": planting_id, "bags": 0.0, "bags_before": [], "rows": [], "added": False}
        before = plant_bags.set_bags(connection, planting_id, bags, body.get("planting_number"))
        model.refresh(connection)
        rows = [row for row in plant_list.list_plantings(connection, dates=True) if row["planting_id"] == planting_id]
    finally:
        connection.close()

    return {"planting_id": planting_id, "bags": bags,
            "bags_before": [{"species_variety": row[0], "row_type": row[1], "planting_number": row[2],
                             "bags_to_plant": row[3]} for row in before],
            "rows": rows, "added": not in_plan}


@route("PATCH", "/plantings/{planting_id}", "Record progress (garden plant status). Body: status (or \"none\"); "
                                             "optional date (YYYY-MM-DD), row_type, planting_number.")
def set_planting_status(data_folder, query, body):
    planting_id = query["path"]["planting_id"]
    status = required(body, "status")
    connection = db.connect(data_folder)
    try:
        before = plant.set_status(connection, planting_id, status, body.get("date"), body.get("row_type"),
                                  body.get("planting_number"))
    finally:
        connection.close()
    return {"planting_id": planting_id, "status": status, "date": body.get("date"),
            "rows": [{"species_variety": row[0], "row_type": row[1], "planting_number": row[2],
                      "status_before": row[3]} for row in before]}


# ================================================================================================ seeds (#102)
LARGEST_SAVED_PAGE = 900_000            # characters: a product page saved from a browser, HTML only


def seed_ingest_folder(data_folder):
    return os.path.join(data_folder, "local", "seed_ingest")


@route("POST", "/seeds/read", "Read a vendor's product page into a record to check (garden seed fetch). Body: url; "
                              "or html (a page saved from your browser) with url, its address. Writes the record to "
                              "local/seed_ingest/; changes nothing in the plan.")
def read_seed_page(data_folder, query, body):
    url = required(body, "url")
    saved_html = body.get("html")
    if saved_html and len(saved_html) > LARGEST_SAVED_PAGE:
        raise GardenError("the saved page is larger than %d characters; save it as 'Webpage, HTML only'"
                          % LARGEST_SAVED_PAGE)
    messages = []

    with tempfile.TemporaryDirectory() as scratch:
        saved_page = None
        if saved_html:
            saved_page = os.path.join(scratch, "saved.html")
            with open(saved_page, "w", encoding="utf-8") as page_file:
                page_file.write(saved_html)
        record_paths = seed.fetch_records([] if saved_html else [url], seed_ingest_folder(data_folder),
                                          saved_page=saved_page, saved_page_url=url if saved_html else None,
                                          say=messages.append, with_images=not saved_html)
    if not record_paths:
        raise GardenError(" ".join(messages) or "nothing was read from %s" % url)

    record_file = os.path.basename(record_paths[0])
    record = seed.read_record(record_paths[0])
    return {"record_file": record_file, "record": without_private_fields(record), "messages": messages,
            "suggested_name": suggested_variety_name(record)}


def without_private_fields(record):
    return {key: value for key, value in record.items() if not key.startswith("_")}


def suggested_variety_name(record):
    """The name `seed apply` would use, or None when it needs one (marketplace listings)."""
    try:
        return seed.variety_name([record])
    except GardenError:
        return None


def record_path(data_folder, record_file):
    """A record in local/seed_ingest/, by file name only: the API never reads a path it was handed."""
    name = os.path.basename(record_file or "")
    if not name.endswith(".json") or name != record_file:
        raise GardenError("record_file must be a record's file name, as /seeds/read returned it")
    path = os.path.join(seed_ingest_folder(data_folder), name)
    if not os.path.isfile(path):
        raise NotFound("no record %s; read the page first (POST /seeds/read)" % name)
    return path


@route("POST", "/seeds/apply", "Add a record's vendor, prices and variety to the garden (garden seed apply). Body: "
                               "record_file (from /seeds/read); optional name (\"Crop 'Cultivar'\"), base, update; "
                               "confirm: true to apply, else what would happen.")
def apply_seed_record(data_folder, query, body):
    record = seed.read_record(record_path(data_folder, required(body, "record_file")))
    name = body.get("name") or None
    variety = seed.variety_name([record], name)
    connection = db.connect(data_folder)
    try:
        exists = variety in seed.read_varieties(connection)
        if not body.get("confirm"):
            return {"applied": False, "variety": variety, "new_variety": not exists,
                    "offers": record["offers"], "update": bool(body.get("update"))}
        report = seed.apply_records(connection, [record], paths.crop_reference(data_folder), name=name,
                                    base=body.get("base") or None, update=bool(body.get("update")),
                                    data_folder=data_folder)
        model.refresh(connection)
    finally:
        connection.close()
    return {"applied": True, "variety": report.variety, "new_variety": report.is_new_variety,
            "lines": report.lines()}


# ================================================================================================ undo: the plan's history
@route("GET", "/history", "The plan's snapshots (garden history), newest first: id, when, subject. Query: limit "
                          "(default 50; 0 for all).")
def get_history(data_folder, query, body):
    limit = int(query.get("limit", 50))
    return [snapshot_summary(entry) for entry in history.entries(data_folder, limit=limit or None)]


@route("POST", "/history", "Keep a snapshot of the plan now (garden history save). Body: optional note; with one, a "
                           "snapshot is always kept. Returns the snapshot, or id null when there was no note and "
                           "nothing changed since the last one.")
def post_history(data_folder, query, body):
    return keep_snapshot(data_folder, (body or {}).get("note") or None)


def keep_snapshot(data_folder, note, keep_unchanged=None):
    """Keep a snapshot now; a note the gardener wrote always keeps one (#356), Ctrl-S's own words only on a change."""
    if not history.available():
        raise GardenError("The plan's history needs the dulwich library (Debian: apt install python3-dulwich).")
    saved = history.save_now(data_folder, note, keep_unchanged=keep_unchanged)

    if saved is None:
        return {"id": None, "subject": "Nothing to save: the plan is as the last snapshot left it."}

    return {"id": saved["id"], "subject": saved["message"].splitlines()[0]}


@route("POST", "/history/{id}/restore", "Bring the plan back to a snapshot (garden history restore); the plan as it "
                                        "is now is kept first. Body: confirm: true.")
def restore_history(data_folder, query, body):
    snapshot_id = query["path"]["id"]
    if (body or {}).get("confirm") is not True:
        raise GardenError("confirm: true to restore (the plan as it is now is kept in the history first)")

    outcome = history.restore(data_folder, snapshot_id, "window: restore " + snapshot_id)
    return {
        "restored": snapshot_summary(outcome["restored"]),
        "kept_before": outcome["before"]["id"] if outcome["before"] else None,
        "now": outcome["after"]["id"] if outcome["after"] else None,
    }


def snapshot_summary(entry):
    """A snapshot as the API gives it: id, short id, when (ISO, local time) and subject."""
    when = datetime.datetime.fromtimestamp(entry["when"]).isoformat(timespec="minutes")
    return {"id": entry["id"], "short": entry["short"], "when": when, "subject": entry["subject"]}


# ================================================================================================ the report
@route("POST", "/report", "Build the PDF report (garden report build) and return its path, pages and sections, for the "
                          "window to open. Without Chromium, a 400 says how to install it.")
def post_report(data_folder, query, body):
    return report_window.make_pdf(data_folder)


@route("GET", "/report", "The newest report PDF made for this garden: its path, when it was made, and whether the "
                         "plan has changed since (stale); all null when none has been made.")
def get_report(data_folder, query, body):
    return report_window.pdf_freshness(data_folder) or {"pdf": None, "made": None, "stale": None}


@route("POST", "/report/open", "Open the newest report PDF in the computer's own PDF viewer.")
def open_report(data_folder, query, body):
    return {"opened": report_window.open_in_viewer(report_window.latest_pdf(data_folder))}


# ================================================================================================ the calendar
@route("POST", "/calendar", "Write the plan's calendar file (garden cal), for a calendar app to import. Body: harvest "
                            "(no, with or only; default no), each (true: one event per task; default garden.toml's).")
def post_calendar(data_folder, query, body):
    body = body or {}
    harvest = body.get("harvest", "no")
    if harvest not in ("no", "with", "only"):
        raise GardenError("harvest is no, with or only")
    return cal.write_calendar(data_folder, harvest=harvest, each=body.get("each"))


@route("POST", "/calendar/open", "Open the calendar file in the computer's calendar app, to import it.")
def open_calendar(data_folder, query, body):
    path = cal.write_calendar(data_folder, dry_run=True)["path"]
    return {"opened": report_window.open_in_viewer(path, "calendar")}


@route("POST", "/calendar/email", "Email the calendar file (#487): a new message in the computer's mail program with the "
                                  ".ics attached, to address and send. 400, naming the file, when there's no mail "
                                  "program here.")
def email_calendar(data_folder, query, body):
    path = cal.write_calendar(data_folder, dry_run=True)["path"]
    return {"attached": report_window.email_file(path, "The garden plan's calendar")}


@route("POST", "/calendar/folder", "Show the folder the calendar file is in, in the computer's file manager, to "
                                   "import it from the calendar app's own menu.")
def show_calendar_folder(data_folder, query, body):
    path = cal.write_calendar(data_folder, dry_run=True)["path"]
    if not os.path.isfile(path):
        raise GardenError("there is no calendar to show yet: make it first")
    return {"opened": report_window.open_in_viewer(os.path.dirname(path), "calendar")}


# ================================================================================================ the journal
@route("GET", "/journal/groups", "The groups to choose a kind of journal entry from, Everyday first, each with its kinds "
                                 "(#496). Needs no garden. Query: for=planting, only the kinds that can name a "
                                 "planting or a variety (#504).", window=True)
def get_journal_groups(window, query, body):
    return journal_window.entry_groups(for_a_planting=(query or {}).get("for") == "planting")


@route("GET", "/journal/types", "The kinds of journal entry (garden log types), each with the details it asks for.")
def get_journal_types(data_folder, query, body):
    return journal_window.entry_types()


@route("GET", "/journal", "The journal's entries, newest first, each with a line saying what it was. Query: limit "
                          "(default 30; 0 for all).")
def get_journal(data_folder, query, body):
    return journal_window.latest_entries(data_folder, limit=int(query.get("limit", 30)))


@route("POST", "/journal", "Record a journal entry (garden log TYPE). Body: entry_type; values ({detail: value}, as "
                           "the type's details name them, and note); optional happened_on (YYYY-MM-DD). A missing "
                           "detail is a warning on the entry, never a refusal.")
def post_journal(data_folder, query, body):
    body = body or {}
    return journal_window.record_entry(data_folder, required(body, "entry_type"), body.get("values") or {},
                                       happened_on=body.get("happened_on"))


# ================================================================================================ the library
@route("POST", "/library/open", "Open a website a library page links to, in the computer's browser (#489). Body: page "
                                "(such as docs/INDEX.md), url (one the page holds).", window=True)
def open_library_link(window, query, body):
    body = body or {}
    return {"opened": library_view.open_link(required(body, "page"), required(body, "url"))}


# ================================================================================================ feedback
@route("POST", "/feedback/open", "Open one of the Feedback page's addresses in the computer's own browser. Body: "
                                 "option (works, idea, bug, area, votes, thanks).", window=True)
def open_feedback(data_folder, query, body):
    return {"opened": feedback.open_option(required(body or {}, "option"))}


@route("POST", "/feedback/works-with-report", "Open the Works on my platform form in the computer's own browser, "
                                             "with garden doctor --report filled in (#493).", window=True)
def open_works_with_report(window, query, body):
    report = doctor.report_text(window.data_folder)
    return {"opened": feedback.open_works_with_report(report)}


# ================================================================================================ describing the API
@route("GET", "/openapi.json", "This description of the API (OpenAPI 3).", window=True)
def describe(data_folder, query, body):
    paths_described = {}
    for method, path, _, handler, summary in ROUTES:
        operation = {"summary": summary, "operationId": handler.__name__,
                     "responses": {"200": {"description": "the result, as JSON"},
                                   "400": {"description": "{\"error\": message}: the request cannot be done"},
                                   "404": {"description": "{\"error\": message}: no such thing"}}}
        if method in ("POST", "PATCH", "PUT"):
            operation["requestBody"] = {"content": {"application/json": {"schema": {"type": "object"}}}}
        paths_described.setdefault(API_PREFIX + path, {})[method.lower()] = operation
    return {"openapi": "3.0.3", "info": {"title": "garden", "version": "1"}, "paths": paths_described}
