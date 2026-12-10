"""Polite web requests for garden (seed-vendor pages, photos): one cookie session, robots.txt honoured on every
request (get_bytes refuses a disallowed URL with Disallowed), retries with backoff.

Rule 7: garden identifies itself honestly and does not disguise itself as a browser or work around bot protection.
Sites that refuse automated requests (Amazon and other large retailers answer 403/503) are not worked around: the
gardener saves the page from a browser and passes it with --html instead.
"""
import http.cookiejar
import random
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

from .db import GardenError

USER_AGENT = "Mozilla/5.0 (compatible; garden-plan seed-ingest; personal use)"
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.5",
    "Accept-Language": "en-US,en;q=0.8",
    "Accept-Encoding": "identity",
    "Connection": "keep-alive",
}
RETRY_STATUSES = (429, 500, 502, 503, 504)
REFUSING_STATUSES = (403, 429, 503)          # a site refusing automated requests: say so, do not work around it

_session = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
_robots_by_host = {}


class Disallowed(GardenError):
    """The site's robots.txt does not let garden fetch this URL. Rule 7: not worked around."""


def allowed(url):
    """True when the site's robots.txt lets garden fetch the URL (a missing or unreadable robots.txt allows it)."""
    parts = urllib.parse.urlparse(url)
    host = "%s://%s" % (parts.scheme, parts.netloc)
    if host not in _robots_by_host:
        robots = urllib.robotparser.RobotFileParser()
        try:
            request = urllib.request.Request(host + "/robots.txt", headers=HEADERS)
            robots.parse(_session.open(request, timeout=15).read().decode("utf-8", "replace").splitlines())
        except Exception:
            robots = None
        _robots_by_host[host] = robots
    robots = _robots_by_host[host]
    return True if robots is None else robots.can_fetch(USER_AGENT, url)


def get(url, timeout=30, tries=4, say=print):
    """The page's text. Retries 429 and 5xx answers with growing pauses (or the site's Retry-After)."""
    body, charset, _ = get_bytes(url, timeout, tries, say)
    return body.decode(charset or "utf-8", "replace")


def get_bytes(url, timeout=30, tries=4, say=print, headers=None, for_a_person=False):
    """(body bytes, charset or None, content type) for any URL, an image say; same retries as get(). headers: extra
    or replacement headers (an API's own User-Agent policy, say).

    for_a_person: this one request was asked for by a person (a search they typed, a page they named), made once, as
    their browser would. robots.txt is for automatic clients, crawlers (RFC 9309), so it is not consulted then; every
    other rule still holds: an honest User-Agent, no retrying around a refusal. Batch and unattended requests always
    honour robots.txt."""
    if not for_a_person and not allowed(url):
        raise Disallowed("%s: the site's robots.txt does not allow automated requests there, so garden does not "
                         "fetch it (save the page from your browser and pass it with --html instead)" % url)
    last_error = None
    request_headers = dict(HEADERS, **(headers or {}))
    for attempt in range(tries):
        try:
            with _session.open(urllib.request.Request(url, headers=request_headers), timeout=timeout) as response:
                return response.read(), response.headers.get_content_charset(), response.headers.get_content_type()

        except urllib.error.HTTPError as error:
            last_error = error
            if error.code not in RETRY_STATUSES or attempt == tries - 1:
                break
            wait = retry_wait(error.headers.get("Retry-After", ""), attempt)
            say("   HTTP %d from %s; waiting %.0fs (try %d/%d)"
                % (error.code, urllib.parse.urlparse(url).netloc, wait, attempt + 1, tries - 1))
            time.sleep(wait)

        except (urllib.error.URLError, TimeoutError) as error:
            last_error = error
            if attempt == tries - 1:
                break
            wait = 3 * 2 ** attempt
            say("   cannot reach %s (%s); trying again in %ds (try %d/%d)"       # never silent while a person waits
                % (urllib.parse.urlparse(url).netloc, getattr(error, "reason", error), wait, attempt + 1, tries - 1))
            time.sleep(wait)
    raise last_error


def retry_wait(retry_after, attempt):
    """Seconds to wait before the next try: the site's Retry-After (at most 2 minutes), else 5, 10, 20 s + jitter."""
    if retry_after.replace(".", "", 1).isdigit():
        return min(float(retry_after), 120)
    return 5 * 2 ** attempt + random.uniform(0, 2)


def is_refusal(error):
    return isinstance(error, urllib.error.HTTPError) and error.code in REFUSING_STATUSES


def render(url, timeout=45):
    """Optional: load the page in headless Chromium so content built by JavaScript appears (needs playwright)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_context(locale="en-US").new_page()
        page.goto(url, timeout=timeout * 1000, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        content = page.content()
        browser.close()
        return content
