#!/usr/bin/env python3
"""Answers GET /api/v1/garden as `garden server run` will (#390), so the phone's search for its desktop can be tested
on an emulator before the desktop's server exists. An emulator reaches this computer at 10.0.2.2, on its own /24.

    python3 phone/tools/garden_identity_stub.py --port 8000
"""
import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

IDENTITY = {"software": "garden", "version": "stub", "garden": "Emulator test garden", "computer": "the test runner"}


class Identity(BaseHTTPRequestHandler):

    def do_GET(self):
        if self.path != "/api/v1/garden":
            self.send_error(404)
            return
        body = json.dumps(IDENTITY).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8000)
    options = parser.parse_args()
    HTTPServer(("0.0.0.0", options.port), Identity).serve_forever()


if __name__ == "__main__":
    main()
