"""`garden serve [--port N]`: your garden in the browser (#25), and the JSON API every client uses (#101).

It answers on 127.0.0.1 only, so no other computer can reach it. Pages are under / (garden/webview.py, read-only);
the API is under /api/v1/ (garden/api.py): GET reads, POST and PATCH change the plan. Changes are accepted only as
JSON from this server's own origin, so a web page elsewhere cannot change your garden through your browser
(cross-site request forgery): browsers cannot send JSON to another site without its permission, which this server
never gives. Stop it with Ctrl-C.
"""
import http.server
import json
import os
from urllib.parse import parse_qsl, urlsplit

from . import api, db, paths, webview, window_gardens
from .db import GardenError
from .cli import OK

TARGET, NAME, HELP = "serve", None, "your garden in the browser, and the JSON API for other clients (#25, #101)"
LOCAL_ONLY = "127.0.0.1"
LARGEST_BODY = 1_000_000            # bytes: a change request is small


def add_arguments(parser):
    parser.add_argument("--port", type=int, default=8765, help="port on 127.0.0.1 (default 8765)")


def make_server(data_folder, port):
    """An HTTP server on 127.0.0.1:port for data_folder (None: no garden yet, a first run: #352). port 0 picks a free
    one. The garden it shows can change while it runs (server.window, a WindowGarden)."""
    window = window_gardens.WindowGarden(data_folder)

    class GardenRequests(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            address = urlsplit(self.path)
            if address.path.startswith(api.API_PREFIX):
                self.answer_api("GET", address, {})
                return
            status, page_html = webview.render(address.path, window)
            self.send(status, "text/html; charset=utf-8", page_html.encode("utf-8"))

        def do_POST(self):
            self.change("POST")

        def do_PATCH(self):
            self.change("PATCH")

        def change(self, method):
            address = urlsplit(self.path)
            refusal = self.refusal()
            if refusal:
                self.send_json(*refusal)
                return
            try:
                body = self.read_json_body()
            except ValueError as problem:
                self.send_json(400, {"error": "the body must be a JSON object: %s" % problem})
                return
            self.answer_api(method, address, body)

        def refusal(self):
            """(status, data) when a change must be refused: not JSON, or from another origin."""
            if not self.path.startswith(api.API_PREFIX):
                return 405, {"error": "the pages are read-only; changes go to %s/..." % api.API_PREFIX}
            content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip()
            if content_type != "application/json":
                return 415, {"error": "send changes as application/json"}
            origin = self.headers.get("Origin")
            own_origins = {"http://%s:%d" % (host, self.server.server_address[1]) for host in (LOCAL_ONLY, "localhost")}
            if origin and origin not in own_origins:
                return 403, {"error": "changes are accepted only from this server's own pages"}
            return None

        def read_json_body(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length > LARGEST_BODY:
                raise ValueError("too large")
            text = self.rfile.read(length).decode("utf-8") if length else "{}"
            body = json.loads(text or "{}")
            if not isinstance(body, dict):
                raise ValueError("not an object")
            return body

        def answer_api(self, method, address, body):
            status, data = api.handle(method, address.path, window.data_folder, dict(parse_qsl(address.query)), body,
                                      window=window)
            self.send_json(status, data)

        def send_json(self, status, data):
            self.send(status, "application/json; charset=utf-8", json.dumps(data, indent=1).encode("utf-8"))

        def send(self, status, content_type, body):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *arguments):      # quiet: the terminal is for the gardener
            pass

    server = http.server.ThreadingHTTPServer((LOCAL_ONLY, port), GardenRequests)
    server.window = window
    return server


def garden_to_serve(data_dir_argument):
    """(data folder or None, what to tell the gardener): the garden garden would use here, or None when there is no
    plan where it looked, so the server opens on the Gardens page of a first run rather than failing on every page
    (#527; @hesco, in chat, 2026-12-23 20:01)."""
    data_folder, workspace, how_chosen = paths.resolve(data_dir_argument)
    if os.path.exists(db.db_path(data_folder)):
        return data_folder, "Serving the garden in %s (%s)." % (workspace or data_folder, how_chosen)

    refuse_outside_the_try_garden(data_folder)

    return None, ("No plan at %s (%s). Opening the Gardens page: start from a sample or make your own there; or "
                  "stop this, cd into your garden or run `garden gardens open NAME`, and start it again; or pass "
                  "--data-dir." % (db.db_path(data_folder), how_chosen))


def refuse_outside_the_try_garden(data_folder):
    """In a try shell, no plan here means the server was started outside the try garden, most often from ../code
    after the tests: an error naming the cd, before any page can fail (#527; @hesco, in chat, 2026-12-23 21:45). A
    grower's first run, outside a try, still opens the Gardens page."""
    try_folder = os.environ.get("GARDEN_TRY_FOLDER")
    if not try_folder:
        return

    raise GardenError("no plan at %s: in a try shell, start garden serve from the try garden, not from here. "
                      "cd \"$GARDEN_TRY_FOLDER/garden\" (%s), then start it again"
                      % (db.db_path(data_folder), os.path.join(try_folder, "garden")))


def run(a, out):
    data_folder, which_garden = garden_to_serve(a.data_dir)
    out.info(which_garden if data_folder else "WARN " + which_garden)

    server = make_server(data_folder, a.port)
    address = "http://%s:%d" % (LOCAL_ONLY, server.server_address[1])
    out.info("Your garden at %s/  (API: %s%s/openapi.json; Ctrl-C stops it)" % (address, address, api.API_PREFIX))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        out.info("Stopped.")
    finally:
        server.server_close()
    return OK
