"""The desktop app's own window, through tauri-driver (WebDriver), on Linux and Windows (#334). Python's standard
library only: WebDriver is plain HTTP and JSON. Notes at the bottom.

    python3 native_window.py APPLICATION SCREENSHOT.png [DRIVER_URL]
"""
import base64
import json
import sys
import time
import urllib.request

DRIVER_URL = "http://127.0.0.1:4444"
WAIT_SECONDS = 20


def call(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read() or b"{}").get("value")


def wait_for_driver(driver_url):
    deadline = time.time() + WAIT_SECONDS
    while time.time() < deadline:
        try:
            call("GET", driver_url + "/status")
            return True
        except OSError:
            time.sleep(0.5)
    return False


def heading_text(session_url):
    """The page's first <h1>, once garden serve has answered inside the window."""
    deadline = time.time() + WAIT_SECONDS
    while time.time() < deadline:
        try:
            element = call("POST", session_url + "/element", {"using": "css selector", "value": "h1"})
            element_id = next(iter(element.values()))
            return call("GET", "%s/element/%s/text" % (session_url, element_id))
        except (OSError, StopIteration, AttributeError):
            time.sleep(0.5)
    return ""


def look(application, screenshot_path, driver_url=DRIVER_URL):
    """Open the app, print its window title and heading, and save a picture of the window."""
    if not wait_for_driver(driver_url):
        print("no tauri-driver at %s" % driver_url)
        return 1

    capabilities = {"capabilities": {"alwaysMatch": {"tauri:options": {"application": application}}}}
    session = call("POST", driver_url + "/session", capabilities)
    session_url = "%s/session/%s" % (driver_url, session["sessionId"])
    try:
        print("title: %s" % call("GET", session_url + "/title"))
        print("heading: %s" % heading_text(session_url))
        with open(screenshot_path, "wb") as picture:
            picture.write(base64.b64decode(call("GET", session_url + "/screenshot")))
        print("screenshot: %s" % screenshot_path)
    finally:
        call("DELETE", session_url)
    return 0


if __name__ == "__main__":
    sys.exit(look(*sys.argv[1:4]))

# native_window.py: the real window, not a browser beside it.
#
# tauri-driver
#   Tauri's WebDriver server (cargo install tauri-driver). It starts the app and hands commands to the platform's own
#   driver: WebKitWebDriver on Linux (Debian: webkit2gtk-driver), msedgedriver on Windows (matching the installed
#   Edge WebView2). macOS has no WebDriver for WKWebView, so it can't be driven this way.
# look APPLICATION SCREENSHOT.png
#   title: the window's title ("Garden"); heading: the first page's <h1>, once garden serve answers inside it;
#   screenshot: a picture of the window, kept beside the platform's baselines for a person to look at.
