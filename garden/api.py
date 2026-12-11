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

from . import db, doctor, paths, plant, plant_list, shop
from .db import GardenError

API_PREFIX = "/api/v1"

ROUTES = []          # (method, compiled path pattern, handler, summary)


def route(method, path, summary):
    """Register a handler. {name} in the path is passed to the handler in query["path"][name]."""
    pattern = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", path) + "$")

    def register(handler):
        ROUTES.append((method, path, pattern, handler, summary))
        return handler
    return register


class NotFound(Exception):
    pass


# ================================================================================================ dispatch
def handle(method, path, data_folder, query=None, body=None):
    """(HTTP status, JSON-ready data) for one request."""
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
        try:
            return 200, to_json_ready(handler(data_folder, arguments, body or {}))
        except NotFound as missing:
            return 404, {"error": str(missing)}
        except GardenError as problem:
            return 400, {"error": str(problem)}

    allowed = [route_method for route_method, _, pattern, _, _ in ROUTES if pattern.match(local_path)]
    if allowed:
        return 405, {"error": "use %s for %s" % (" or ".join(allowed), path)}
    return 404, {"error": "no API route %s" % path}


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
@route("GET", "/plantings", "Plantings in plan order. Query: enabled, draft, dates (1 = yes), status, variety.")
def get_plantings(data_folder, query, body):
    connection = db.connect(data_folder, readonly=not flag(query, "dates"))
    try:
        return plant_list.list_plantings(connection, enabled=flag(query, "enabled"), draft=flag(query, "draft"),
                                         status=query.get("status"), variety=query.get("variety"),
                                         dates=flag(query, "dates"))
    finally:
        connection.close()


@route("GET", "/shop", "What to buy for the plan: bags by best size, soil, seed, plants, totals (garden shop).")
def get_shop(data_folder, query, body):
    return shop.shopping_for_garden(data_folder)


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
                                    "confirm: true to apply.")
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
        applied = bool(body.get("confirm")) and bool(to_add)
        if applied:
            db.backup(db.db_path(data_folder), data_folder, "before-enable")
            with connection:
                plant.insert_rows(connection, variety, crop, to_add)
    finally:
        connection.close()
    return {"applied": applied, "window": list(window_key), "added": to_add,
            "already_in_plan": [row for row in planned if row not in to_add]}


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


# ================================================================================================ describing the API
@route("GET", "/openapi.json", "This description of the API (OpenAPI 3).")
def describe(data_folder, query, body):
    paths_described = {}
    for method, path, _, handler, summary in ROUTES:
        operation = {"summary": summary, "operationId": handler.__name__,
                     "responses": {"200": {"description": "the result, as JSON"},
                                   "400": {"description": "{\"error\": message}: the request cannot be done"},
                                   "404": {"description": "{\"error\": message}: no such thing"}}}
        if method in ("POST", "PATCH"):
            operation["requestBody"] = {"content": {"application/json": {"schema": {"type": "object"}}}}
        paths_described.setdefault(API_PREFIX + path, {})[method.lower()] = operation
    return {"openapi": "3.0.3", "info": {"title": "garden", "version": "1"}, "paths": paths_described}
