"""#390: the phone finds garden on its network: one HTTP question per address, on the sync port."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from garden_phone import discovery, settings


class Answering(BaseHTTPRequestHandler):
    reply = {"software": "garden", "version": "0.40.0", "garden": "Kitchen garden", "computer": "marcus012"}

    def do_GET(self):
        if self.path != discovery.IDENTITY_PATH:
            self.send_error(404)
            return
        body = json.dumps(self.reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *arguments):
        pass


class SomethingElse(Answering):
    reply = {"name": "a printer"}


def serve(handler):
    server = HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_a_garden_answering_is_found_with_what_it_says_about_itself():
    server = serve(Answering)
    try:
        found = discovery.ask("127.0.0.1", server.server_port)
    finally:
        server.shutdown()

    assert found.garden == "Kitchen garden" and found.computer == "marcus012" and found.version == "0.40.0"
    assert found.url == "http://127.0.0.1:%d" % server.server_port


def test_anything_else_on_the_port_and_silence_are_passed_over():
    server = serve(SomethingElse)
    try:
        assert discovery.ask("127.0.0.1", server.server_port) is None
    finally:
        server.shutdown()

    closed = HTTPServer(("127.0.0.1", 0), Answering)
    port = closed.server_port
    closed.server_close()
    assert discovery.ask("127.0.0.1", port, timeout=0.3) is None


def test_every_neighbour_on_the_24_is_asked_but_the_phone_itself():
    addresses = discovery.neighbours("192.168.1.37")
    assert len(addresses) == 253
    assert addresses[0] == "192.168.1.1" and addresses[-1] == "192.168.1.254"
    assert "192.168.1.37" not in addresses


def test_look_for_gardens_asks_each_address_on_the_port_and_keeps_the_answers():
    asked = []

    def asker(address, port):
        asked.append((address, port))
        if address == "10.0.0.20":
            return discovery.Found(address, port, "Kitchen garden", "marcus012", "0.40.0")
        return None

    found = discovery.look_for_gardens(8123, ["10.0.0.%d" % number for number in range(1, 30)], asker)
    assert [garden.address for garden in found] == ["10.0.0.20"]
    assert len(asked) == 29 and all(port == 8123 for address, port in asked)


def test_the_phone_says_which_port_it_scans():
    assert discovery.scanning_message(8000, "192.168.1.37") == "Looking for garden on port 8000 at 192.168.1.1 to 192.168.1.254."
    assert discovery.scanning_message(8000, None).startswith("No network")


def test_settings_keep_the_port_and_refuse_a_bad_one(tmp_path):
    assert settings.load(tmp_path)["sync_port"] == 8000
    settings.save(tmp_path, sync_port=8123)
    assert settings.load(tmp_path)["sync_port"] == 8123
    assert settings.valid_port("70000") is None and settings.valid_port("8080") == 8080
