"""Finding garden on the home network (#390): one ordinary HTTP request to each address of the phone's own network,
on the sync port, asking `GET /api/v1/garden`. Nothing privileged and no port scan: 254 questions, a few seconds.
Plain functions, no interface, so the app and the tests share them. Notes at the bottom."""
import ipaddress
import json
import socket
import urllib.request
from concurrent.futures import ThreadPoolExecutor

DEFAULT_PORT = 8000
IDENTITY_PATH = "/api/v1/garden"
SOFTWARE = "garden"
TIMEOUT_SECONDS = 0.8
AT_ONCE = 64


class Found:
    """A garden answering on the network: where, and what it said about itself."""

    def __init__(self, address, port, garden, computer, version):
        self.address = address
        self.port = port
        self.garden = garden
        self.computer = computer
        self.version = version

    @property
    def url(self):
        return "http://%s:%d" % (self.address, self.port)

    def describe(self):
        return "%s, on %s (%s:%d)" % (self.garden or "a garden", self.computer or "a computer", self.address, self.port)


def own_address():
    """The phone's address on its network, or None when it has none. Connecting a UDP socket sends nothing: it only
    asks the phone which of its addresses would be used."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))
        address = probe.getsockname()[0]
    except OSError:
        return None
    finally:
        probe.close()

    if address.startswith("127.") or address == "0.0.0.0":
        return None
    return address


def neighbours(address):
    """Every other address of the phone's /24: for 192.168.1.37, 192.168.1.1 to .254 but .37."""
    network = ipaddress.ip_network(address + "/24", strict=False)
    return [str(host) for host in network.hosts() if str(host) != address]


def ask(address, port, timeout=TIMEOUT_SECONDS):
    """Is garden answering at this address and port? A Found, or None for silence or anything else answering."""
    url = "http://%s:%d%s" % (address, port, IDENTITY_PATH)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            answer = json.loads(response.read(4096).decode("utf-8"))
    except (OSError, ValueError):
        return None

    if not isinstance(answer, dict) or answer.get("software") != SOFTWARE:
        return None
    return Found(address, port, answer.get("garden"), answer.get("computer"), answer.get("version"))


def look_for_gardens(port=DEFAULT_PORT, addresses=None, asker=ask):
    """Ask every address at once (AT_ONCE at a time) and return the gardens that answered, in address order."""
    if addresses is None:
        mine = own_address()
        addresses = neighbours(mine) if mine else []

    with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
        answers = list(pool.map(lambda address: asker(address, port), addresses))
    return [found for found in answers if found is not None]


def scanning_message(port, address):
    """What the phone says while it looks (@hesco, 2026-12-19: "It should announce that it is scanning port 8000")."""
    if address is None:
        return "No network: connect to your home Wi-Fi, then look again."
    network = address.rsplit(".", 1)[0]
    return "Looking for garden on port %d at %s.1 to %s.254." % (port, network, network)

# discovery.py: how the phone finds the desktop for a sync (#390).
#
# own_address
#   The UDP connect is to 192.0.2.1, a documentation address (RFC 5737): no packet is sent, so it works with no
#   internet; only a route is needed, which any Wi-Fi network gives.
# neighbours
#   A home network is a /24 (255.255.255.0) almost always; a larger one is covered by typing the address by hand.
# ask
#   GET /api/v1/garden, which `garden server run` answers (#390) with software, version, garden and computer. A
#   reply from anything else on the port is passed over. 4 KB is read at most.
# look_for_gardens
#   64 at a time with a 0.8 s timeout: 254 addresses in about 3 to 4 seconds when nothing answers.
