"""`garden serve [--port N]`: your garden in the browser (#25), and the JSON API every client uses (#101).

It answers on 127.0.0.1 only, so no other computer can reach it. Pages are under / (garden/webview.py, read-only);
the API is under /api/v1/ (garden/api.py): GET reads, POST and PATCH change the plan. Changes are accepted only as
JSON from this server's own origin, so a web page elsewhere cannot change your garden through your browser
(cross-site request forgery): browsers cannot send JSON to another site without its permission, which this server
never gives. Stop it with Ctrl-C.
"""
import http.server
import json
from urllib.parse import parse_qsl, urlsplit

from . import api, crash, db, webview, window_gardens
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
            try:
                status, page_html = webview.render(address.path, window)
            except Exception as problem:
                status, page_html = 500, webview.bug_page(*crash.handle(problem, "showing the page %s" % address.path,
                                                                        window.data_folder))
            self.send(status, "text/html; charset=utf-8", page_html.encode("utf-8"))

        def do_POST(self):
            self.change("POST")

        def do_PATCH(self):
            self.change("PATCH")

        def do_PUT(self):
            self.change("PUT")

        def do_DELETE(self):
            self.change("DELETE")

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
            # an empty DELETE carries nothing to type; like any DELETE, a browser asks before sending it cross-origin
            empty_delete = self.command == "DELETE" and not int(self.headers.get("Content-Length") or 0)
            if content_type != "application/json" and not empty_delete:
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
            try:
                status, data = api.handle(method, address.path, window.data_folder, dict(parse_qsl(address.query)),
                                          body, window=window)
            except Exception as problem:
                lines, saved_path = crash.handle(problem, "answering %s %s" % (method, address.path),
                                                 window.data_folder)
                status, data = 500, {"error": " ".join(lines), "bug": True, "details_file": saved_path}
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


def run(a, out):
    data_folder = db.data_dir(a.data_dir)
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
