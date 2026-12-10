"""Photos and charts for the varieties you grow (#29): `garden images add`, `garden images fetch`, `garden images
charts`.

Photos: up to three identification photos per variety (seedling, plant, edible part) in
DATA/local/photos/<variety slug>/{seedling,plant,edible}.jpg, credited in DATA/local/photos/credits.json, where the
report finds them. The vendors' own product photos (#27) come first in the report; these fill in the rest. Your own
photo under the same name is always used as it is.

Where photos come from (rule 7, decided on #77): a person picks each one. garden does not search unattended:
robots.txt is for automatic clients (RFC 9309), and an unattended search of every variety is one. A search a person
types is not: it is one request made for them, as their browser would (Google's user-triggered fetchers work the same
way), through Wikimedia's API, which is there for programs acting for people:

    garden images search "Kale (variety TBD)" plant          # candidates, with license and author
    garden images add "Kale (variety TBD)" plant 'https://commons.wikimedia.org/wiki/File:Some_kale.jpg'

`add` takes any Commons address for the file (its file page, the image, or a thumbnail as copied from a browser),
asks the Commons API for that one file's license and author (the machine-readable metadata its page shows), accepts
open licenses only (public domain, CC0, CC BY, CC BY-SA), and downloads the image; a file page saved from your
browser works too (--html, read from its licensetpl_* and fileinfotpl_aut markup). `images fetch` runs unattended, so it honors robots.txt: it downloads again any photo credits.json records
that is missing (a fresh clone, say), and lists what has none yet.

Charts: one weekly harvest chart per variety, from the database and garden.model (the report's own charts),
written to DATA/local/out/images/<slug>.svg (or .png).

No printing, no prompts (#25): `say` receives the progress lines; the functions return what they did.
"""
import json
import os
import re
import time
import urllib.parse

from . import version, webfetch
from .db import GardenError

# The file's name in any address Commons gives for it: its file page, the image itself, or a thumbnail of it.
COMMONS_FILE_NAME = (re.compile(r"^https?://commons\.(?:m\.)?wikimedia\.org/wiki/(?:File|Image):([^?#]+)"),
                     re.compile(r"^https?://commons\.(?:m\.)?wikimedia\.org/w/index\.php\?(?:.*&)?title=File:([^&#]+)"),
                     re.compile(r"^https?://(?:upload|thumb)\.wikimedia\.org/wikipedia/commons/thumb/\w/\w\w/([^/?#]+)/"),
                     re.compile(r"^https?://(?:upload|thumb)\.wikimedia\.org/wikipedia/commons/\w/\w\w/([^/?#]+)"))
OPEN_LICENSE = re.compile(r"^(CC0|Public domain|PD|CC[ -]BY(-SA)?([ -]\d(\.\d)?)?)\b", re.I)
PHOTO_EXTENSIONS = (".jpg", ".jpeg", ".png")
KINDS = ("seedling", "plant", "edible")
CREDITS_FILE = "credits.json"


def user_agent():
    return "garden-plan-photo-fetch/%s (https://github.com/hesco/garden_plan; personal garden planning)" % (
        version.describe())


def photo_folder(data_folder):
    return os.path.join(data_folder, "local", "photos")


def chart_folder(data_folder):
    return os.path.join(data_folder, "local", "out", "images")


def slug(text):
    """The folder name for a variety: the report uses the same one."""
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:60]


def enabled_varieties(connection, only=None):
    names = {name.split(" — ")[0] for (name,) in connection.execute(
        "SELECT species_variety FROM plantings WHERE COALESCE(bags_to_plant, 0) > 0")}
    return sorted(name for name in names if not only or only.lower() in name.lower())


def existing_photo(folder, kind):
    for extension in PHOTO_EXTENSIONS:
        path = os.path.join(folder, kind + extension)
        if os.path.exists(path):
            return path
    return None


# ----------------------------------------------------------------------------------------------- credits
def read_credits(folder):
    path = os.path.join(folder, CREDITS_FILE)
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as credits_file:
        return json.load(credits_file)


def write_credits(folder, credits):
    with open(os.path.join(folder, CREDITS_FILE), "w", encoding="utf-8") as credits_file:
        json.dump(credits, credits_file, indent=1, ensure_ascii=False)


# ----------------------------------------------------------------------------------------------- fetching
class PoliteClient:
    """One request at a time, at least `pause_seconds` apart, with an honest User-Agent that names the project
    (Wikimedia's User-Agent policy). Every request goes through webfetch, which honors robots.txt."""

    def __init__(self, pause_seconds=2.0, sleep=time.sleep, clock=time.time):
        self.pause_seconds = pause_seconds
        self.sleep = sleep
        self.clock = clock
        self.last_request = 0.0

    def get_bytes(self, url, say, for_a_person=False):
        wait = self.pause_seconds - (self.clock() - self.last_request)
        if wait > 0:
            self.sleep(wait)
        self.last_request = self.clock()
        body, _, _ = webfetch.get_bytes(url, timeout=60, tries=7, say=say, headers={"User-Agent": user_agent()},
                                        for_a_person=for_a_person)
        return body


COMMONS_API = "https://commons.wikimedia.org/w/api.php"
KIND_WORDS = {"seedling": "seedling", "plant": "plant", "edible": "harvest"}


def search_term(variety):
    """'Tomato (variety TBD)' -> 'tomato'; "Asparagus crowns" -> 'asparagus'; "Kale 'Lacinato'" -> 'kale'."""
    text = re.sub(r"\(.*?\)|'.*?'", "", variety)
    text = re.sub(r"\b(crowns?|cloves?|bulbs?|sets?|slips?|seed|starts?|TBD)\b", "", text, flags=re.I)
    return " ".join(text.split()).lower()


def search_commons(query, client=None, say=print, limit=12):
    """Open-license photos on Wikimedia Commons for a search a person typed: one request to the Commons API, made
    for that person (webfetch for_a_person), as Wikimedia's API is meant to be used by programs acting for people.
    Returns [{"title", "page", "license", "author", "thumb"}] for the person to choose from (`images add`)."""
    client = client or PoliteClient()
    parameters = {"action": "query", "format": "json", "generator": "search", "gsrsearch": query + " filetype:bitmap",
                  "gsrnamespace": 6, "gsrlimit": limit * 2, "prop": "imageinfo", "iiprop": "url|extmetadata|mime",
                  "iiurlwidth": 400, "maxlag": 5}
    answer = json.loads(client.get_bytes(COMMONS_API + "?" + urllib.parse.urlencode(parameters), say,
                                         for_a_person=True))
    pages = sorted(answer.get("query", {}).get("pages", {}).values(), key=lambda page: page.get("index", 99))

    candidates = []
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        metadata = info.get("extmetadata", {})
        license = metadata.get("LicenseShortName", {}).get("value", "")
        if info.get("mime") != "image/jpeg" or not OPEN_LICENSE.match(license):
            continue
        author = " ".join(re.sub("<.*?>", " ", metadata.get("Artist", {}).get("value", "") or "").split())
        candidates.append({"title": page["title"], "page": info.get("descriptionurl"), "license": license,
                           "author": author or "unknown", "thumb": info.get("thumburl")})
        if len(candidates) == limit:
            break
    return candidates


def commons_file_name(url):
    """'Quiabo.jpg' from any Commons address for the file: its file page (/wiki/File:Quiabo.jpg), the image
    (upload.wikimedia.org/wikipedia/commons/5/54/Quiabo.jpg) or a thumbnail (…/thumb/5/54/Quiabo.jpg/960px-…),
    with or without a query string. None when the address is not one of these."""
    for pattern in COMMONS_FILE_NAME:
        found = pattern.match(url.strip())
        if found:
            return urllib.parse.unquote(found.group(1)).replace("_", " ")
    return None


def commons_file_page(file_name):
    return "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(file_name.replace(" ", "_"))


def commons_file_info(file_name, client, say):
    """The image and its credit from the Commons API (the same machine-readable metadata the file page shows),
    for a file the person named. GardenError when there is no such file, or its license is not an open one."""
    parameters = {"action": "query", "format": "json", "titles": "File:" + file_name, "prop": "imageinfo",
                  "iiprop": "url|extmetadata|mime", "iiurlwidth": 1200, "maxlag": 5}
    answer = json.loads(client.get_bytes(COMMONS_API + "?" + urllib.parse.urlencode(parameters), say,
                                         for_a_person=True))
    page = next(iter(answer.get("query", {}).get("pages", {}).values()), {})
    page_url = commons_file_page(file_name)
    if "missing" in page or not page.get("imageinfo"):
        raise GardenError("no file named %r on Wikimedia Commons (%s)" % (file_name, page_url))

    info = page["imageinfo"][0]
    metadata = info.get("extmetadata", {})
    license = metadata.get("LicenseShortName", {}).get("value", "")
    if not OPEN_LICENSE.match(license):
        raise GardenError("%s: license %r is not an open one (public domain, CC0, CC BY, CC BY-SA)"
                          % (page_url, license or "none given"))

    author = " ".join(re.sub("<.*?>", " ", metadata.get("Artist", {}).get("value", "") or "").split())
    return PhotoPage(image_url=info.get("thumburl") or info.get("url"), license=license, author=author or "unknown",
                     license_link=metadata.get("LicenseUrl", {}).get("value", ""),
                     title=page.get("title", "File:" + file_name), page=info.get("descriptionurl") or page_url)


class PhotoPage(dict):
    """What a Commons file page says about its image: image_url, license, license_link, author, title, page."""


def parse_commons_file_page(page_html, page_url):
    """The image and its credit from a Commons file page's machine-readable markup. GardenError when the page has
    no machine-readable license, or the license is not an open one."""
    license = first_text(page_html, r'class="[^"]*\blicensetpl_short\b[^"]*"[^>]*>(.*?)</')
    if not license:
        raise GardenError("%s: no machine-readable license on the page (not a Commons file page?)" % page_url)
    if not OPEN_LICENSE.match(license):
        raise GardenError("%s: license %r is not an open one (public domain, CC0, CC BY, CC BY-SA)" % (page_url,
                                                                                                    license))

    author = (first_text(page_html, r'class="[^"]*\blicensetpl_attr\b[^"]*"[^>]*>(.*?)</span>')
              or first_text(page_html, r'id="fileinfotpl_aut"[^>]*>.*?</td>\s*<td[^>]*>(.*?)</td>'))
    image_url = (first_attribute(page_html, r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"')
                 or first_attribute(page_html, r'class="fullImageLink"[^>]*>\s*<a href="([^"]+)"'))
    if not image_url:
        raise GardenError("%s: no image link on the page" % page_url)
    if image_url.startswith("//"):
        image_url = "https:" + image_url

    return PhotoPage(image_url=image_url, license=license, author=author or "unknown",
                     license_link=first_text(page_html, r'class="[^"]*\blicensetpl_link\b[^"]*"[^>]*>(.*?)</'),
                     title=urllib.parse.unquote(page_url.rsplit("/wiki/", 1)[-1]).replace("_", " "), page=page_url)


def first_text(page_html, pattern):
    """The first match's text, tags removed and entities decoded, or ""."""
    import html
    found = re.search(pattern, page_html, re.S)
    if not found:
        return ""
    return " ".join(html.unescape(re.sub(r"<.*?>", " ", found.group(1))).split())


def first_attribute(page_html, pattern):
    import html
    found = re.search(pattern, page_html, re.S)
    return html.unescape(found.group(1)) if found else ""


def add_photo(data_folder, variety, kind, url, saved_page=None, client=None, say=print):
    """Use a Commons image the gardener picked as `kind` for `variety`. url: any Commons address for it (file page,
    image or thumbnail); its license and author come from the Commons API. saved_page: the file page as saved from
    a browser, read instead (no request for it). Returns the credit recorded."""
    if kind not in KINDS:
        raise GardenError("kind must be one of %s" % ", ".join(KINDS))
    file_name = commons_file_name(url)
    if not file_name:
        raise GardenError("give a Wikimedia Commons address for the image: its file page "
                          "(https://commons.wikimedia.org/wiki/File:...) or the image itself (upload.wikimedia.org/...)")

    client = client or PoliteClient()
    page_url = commons_file_page(file_name)
    if saved_page:
        with open(saved_page, encoding="utf-8", errors="replace") as page_file:
            photo = parse_commons_file_page(page_file.read(), page_url)
    else:
        photo = commons_file_info(file_name, client, say)
        page_url = photo["page"]
    image = client.get_bytes(photo["image_url"], say, for_a_person=True)

    folder = photo_folder(data_folder)
    variety_folder = os.path.join(folder, slug(variety))
    os.makedirs(variety_folder, exist_ok=True)
    with open(os.path.join(variety_folder, kind + ".jpg"), "wb") as photo_file:
        photo_file.write(image)

    credit = {"title": photo["title"], "license": photo["license"], "license_link": photo["license_link"],
              "author": photo["author"], "page": page_url, "image_url": photo["image_url"]}
    credits = read_credits(folder)
    credits["%s/%s" % (slug(variety), kind)] = credit
    write_credits(folder, credits)
    say("ok    %s %s - %s (%s, %s)" % (variety, kind, photo["title"], photo["license"], photo["author"]))
    return credit


def fetch_photos(connection, folder, only=None, pause_seconds=5.0, say=print, client=None):
    """Download again the credited photos that are missing (from the image address credits.json records), and list
    the enabled varieties' photos that have no source yet. Returns {"varieties", "wanted", "present", "fetched":
    [key], "without_source": [key], "failed": [(key, error)]}. Nothing is searched for."""
    os.makedirs(folder, exist_ok=True)
    client = client or PoliteClient(pause_seconds)
    credits = read_credits(folder)
    varieties = enabled_varieties(connection, only)
    result = {"varieties": varieties, "fetched": [], "without_source": [], "failed": []}

    for variety in varieties:
        variety_folder = os.path.join(folder, slug(variety))
        for kind in KINDS:
            if existing_photo(variety_folder, kind):
                continue
            key = "%s/%s" % (slug(variety), kind)
            credit = credits.get(key)
            if not credit or not credit.get("image_url"):
                result["without_source"].append(key)
                continue
            try:
                image = client.get_bytes(credit["image_url"], say)
            except Exception as error:
                result["failed"].append((key, str(error)))
                say("  failed: %s %s: %s" % (variety, kind, error))
                continue
            os.makedirs(variety_folder, exist_ok=True)
            with open(os.path.join(variety_folder, kind + ".jpg"), "wb") as photo_file:
                photo_file.write(image)
            result["fetched"].append(key)
            say("ok    %s %s - %s" % (variety, kind, credit["title"]))

    result["wanted"] = len(varieties) * len(KINDS)
    result["present"] = sum(1 for variety in varieties for kind in KINDS
                            if existing_photo(os.path.join(folder, slug(variety)), kind))
    return result


# ----------------------------------------------------------------------------------------------- charts
def make_charts(connection, data_folder, out_folder=None, image_format="svg", only=None):
    """One harvest chart per variety with an enabled planting, from the database and garden.model (the report's
    own charts). Returns [path]."""
    from .model import inputs as plan_inputs
    from . import model
    from .report import charts, content

    inputs = plan_inputs.read_inputs(connection)
    plan = content.PlanView(inputs, model.calculate_from_inputs(inputs), connection)
    out_folder = out_folder or chart_folder(data_folder)
    os.makedirs(out_folder, exist_ok=True)

    written = []
    for variety in enabled_varieties(connection, only):
        bagged = [row for row in plan.rows if row["variety"] == variety and row["row_type"] != content.START_INDOORS]
        chart, totals = content.harvest_chart(variety, bagged)
        totals_text = "enabled: %.1f lb" % totals["enabled_lb"]
        if totals["all_lb"] > totals["enabled_lb"]:
            totals_text += "  |  if all enabled: %.1f lb" % totals["all_lb"]
        path = os.path.join(out_folder, "%s.%s" % (slug(variety), image_format))
        charts.save_chart(chart, path, totals_text=totals_text)
        written.append(path)
    return written
