"""`garden serve [--port N]`: a read-only view of your garden in the browser (#25 spike).

It answers on 127.0.0.1 only, so no other computer can reach it, and only GET requests. Stop it with Ctrl-C. The pages
are in garden/webview.py and use the same API endpoints a GUI would.
"""
import http.server

from . import db, webview
from .cli import OK

TARGET, NAME, HELP = "serve", None, "a read-only view of your garden in the browser (spike for the GUI, #25)"
LOCAL_ONLY = "127.0.0.1"


def add_arguments(parser):
    parser.add_argument("--port", type=int, default=8765, help="port on 127.0.0.1 (default 8765)")


def make_server(data_folder, port):
    """An HTTP server on 127.0.0.1:port that renders webview pages for data_folder. port 0 picks a free one."""

    class GardenPages(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            status, page_html = webview.render(self.path.split("?")[0], data_folder)
            body = page_html.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *arguments):      # quiet: the terminal is for the gardener
            pass

    return http.server.ThreadingHTTPServer((LOCAL_ONLY, port), GardenPages)


def run(a, out):
    data_folder = db.data_dir(a.data_dir)
    server = make_server(data_folder, a.port)
    out.info("Your garden at http://%s:%d/  (read-only; Ctrl-C stops it)" % (LOCAL_ONLY, server.server_address[1]))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        out.info("Stopped.")
    finally:
        server.server_close()
    return OK
