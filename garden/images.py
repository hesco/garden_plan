"""Photos and charts for the varieties you grow (#29): `garden images fetch` and `garden images charts`.

Photos: for every variety with a planting enabled, three identification photos (young plant, mature plant, edible
part) from Wikimedia Commons, open licences only (CC0, public domain, CC BY, CC BY-SA), with their credits. They go to
DATA/local/photos/<variety slug>/{seedling,plant,edible}.jpg and DATA/local/photos/credits.json, where the report
finds them. Only missing photos are searched for. Delete one to get the next candidate (the rejected one is
remembered); put your own photo there under the same name to use it instead. The vendors' own product photos (#27)
come first in the report; these fill in the rest.

Wikimedia Commons is searched through its API (commons.wikimedia.org/w/api.php), under Wikimedia's API access policy:
garden names itself and its project in the User-Agent, makes one request at a time with a pause between them, and
backs off when asked. robots.txt there is for crawlers of the wiki's pages, which this is not; see Usage.md 5.8.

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

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
OPEN_LICENCE = re.compile(r"^(CC0|Public domain|PD|CC[ -]BY(-SA)?[ -]?\d?\.?\d?)", re.I)
PHOTO_EXTENSIONS = (".jpg", ".jpeg", ".png")
SEARCHES = {                               # kind: the searches tried in order ({term} is the crop)
    "seedling": ["{term} seedling first true leaves", "{term} young plant seedling"],
    "plant": ["{term} plant growing", "{term} plant"],
    "edible": ["{term} harvest", "{term} fruit", "{term} edible"],
}
CREDITS_FILE = "credits.json"
REJECTED = "_rejected"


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


def search_term(variety):
    """'Tomato (variety TBD)' -> 'tomato'; "Asparagus crowns" -> 'asparagus'; "Kale 'Lacinato'" -> 'kale'."""
    text = re.sub(r"\(.*?\)|'.*?'", "", variety)
    text = re.sub(r"\b(crowns?|cloves?|bulbs?|sets?|slips?|seed|starts?|TBD)\b", "", text, flags=re.I)
    return " ".join(text.split()).lower()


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


def remember_deleted_photos(folder, credits):
    """A credited photo you deleted was a wrong pick: remember it, so the next search skips it. A photo you replaced
    with your own (a .png, say) loses the old credit."""
    rejected = credits.setdefault(REJECTED, {})
    newly_rejected = []
    for key in [key for key in credits if key != REJECTED]:
        variety_folder, kind = os.path.join(folder, os.path.dirname(key)), os.path.basename(key)
        if not existing_photo(variety_folder, kind):
            rejected.setdefault(key, []).append(credits.pop(key)["title"])
            newly_rejected.append(key)
        elif not os.path.exists(os.path.join(variety_folder, kind + ".jpg")):
            credits.pop(key)
    return newly_rejected


# ----------------------------------------------------------------------------------------------- fetching
class PoliteClient:
    """One request at a time, at least `pause_seconds` apart, with an honest User-Agent (Wikimedia's API policy)."""

    def __init__(self, pause_seconds=5.0, sleep=time.sleep, clock=time.time):
        self.pause_seconds = pause_seconds
        self.sleep = sleep
        self.clock = clock
        self.last_request = 0.0

    def get_bytes(self, url, say):
        wait = self.pause_seconds - (self.clock() - self.last_request)
        if wait > 0:
            self.sleep(wait)
        self.last_request = self.clock()
        body, _, _ = webfetch.get_bytes(url, timeout=60, tries=7, say=say, headers={"User-Agent": user_agent()})
        return body


def wikimedia_search(client, query, skip_titles, say):
    """(image URL, credit) of the best open-licence JPEG for a search, or None."""
    parameters = {"action": "query", "format": "json", "generator": "search", "gsrsearch": query + " filetype:bitmap",
                  "gsrnamespace": 6, "gsrlimit": 25, "prop": "imageinfo", "iiprop": "url|extmetadata|mime",
                  "iiurlwidth": 900, "maxlag": 5}
    answer = json.loads(client.get_bytes(COMMONS_API + "?" + urllib.parse.urlencode(parameters), say))
    pages = sorted(answer.get("query", {}).get("pages", {}).values(), key=lambda page: page.get("index", 99))
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        metadata = info.get("extmetadata", {})
        licence = metadata.get("LicenseShortName", {}).get("value", "")
        if (info.get("mime") == "image/jpeg" and OPEN_LICENCE.match(licence) and info.get("thumburl")
                and page["title"] not in skip_titles):
            author = re.sub("<.*?>", "", metadata.get("Artist", {}).get("value", "") or "")
            return info["thumburl"], {"title": page["title"], "license": licence, "author": author,
                                      "page": info.get("descriptionurl")}
    return None


def fetch_photos(connection, folder, only=None, pause_seconds=5.0, say=print, search=wikimedia_search, client=None):
    """Fetch the missing photos for the enabled varieties. Returns {"varieties", "wanted", "present", "fetched":
    [key], "not_found": [key], "failed": [(key, error)], "rejected": [key]}."""
    os.makedirs(folder, exist_ok=True)
    client = client or PoliteClient(pause_seconds)
    credits = read_credits(folder)
    result = {"varieties": enabled_varieties(connection, only), "fetched": [], "not_found": [], "failed": [],
              "rejected": remember_deleted_photos(folder, credits)}

    for variety in result["varieties"]:
        for kind, searches in SEARCHES.items():
            fetch_one(client, folder, credits, variety, kind, searches, search, result, say)
            write_credits(folder, credits)                 # after each photo: an interrupted run keeps its work

    write_credits(folder, credits)
    result["wanted"] = len(result["varieties"]) * len(SEARCHES)
    result["present"] = sum(1 for variety in result["varieties"] for kind in SEARCHES
                            if existing_photo(os.path.join(folder, slug(variety)), kind))
    return result


def fetch_one(client, folder, credits, variety, kind, searches, search, result, say):
    variety_folder = os.path.join(folder, slug(variety))
    if existing_photo(variety_folder, kind):
        return
    key = "%s/%s" % (slug(variety), kind)
    used = {credit["title"] for name, credit in credits.items() if name != REJECTED and name.startswith(slug(variety) + "/")}
    skip = set(credits.get(REJECTED, {}).get(key, [])) | used

    for query in searches:
        try:
            hit = search(client, query.format(term=search_term(variety)), skip, say)
        except Exception as error:
            result["failed"].append((key, "search: %s" % error))
            say("  search failed: %s %s: %s" % (variety, kind, error))
            return
        if not hit:
            continue
        image_url, credit = hit
        try:
            image = client.get_bytes(image_url, say)
        except Exception as error:
            result["failed"].append((key, "download: %s" % error))
            say("  download failed: %s %s: %s" % (variety, kind, error))
            continue
        os.makedirs(variety_folder, exist_ok=True)
        with open(os.path.join(variety_folder, kind + ".jpg"), "wb") as photo_file:
            photo_file.write(image)
        credits[key] = credit
        result["fetched"].append(key)
        say("ok    %s %s - %s" % (variety, kind, credit["title"]))
        return
    result["not_found"].append(key)
    say("none  %s %s" % (variety, kind))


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
