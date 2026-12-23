"""Seeds into the plan: vendor pages become a variety, its vendor and dated seed prices, in the database (#46).

    paths = fetch_records(["https://www.rareseeds.com/products/arugula-wild-rocket"], out_folder)   # pages -> records
    report = apply_records(connection, [read_record(path) for path in paths], reference_path)       # records -> tables
    fill_blanks(connection, reference_path, variety="Arugula 'Wild Rocket'")                         # gaps from the crop
    rename_variety(connection, "Arugula 'Wild Rocket'", "Arugula 'Wild Rocket' (Baker Creek)")

A record (seedpage.parse_page) holds what one page says: vendor, product, price options, growing facts. Applying records
for one variety:
  - seed_vendors: one row per vendor, matched by web domain;
  - seed_costs: one dated row per price option per record; the same record applied again on the same day corrects its
    rows instead of adding new ones;
  - varieties: a new row (an existing one is left alone unless update=True). Each value comes from the page(s) (the
    median when several pages give numbers), else from the crop's generic profile (its "(variety TBD)" row, or
    crop_reference.json), else blank. Every value gets a provenance row: researched (the page's URL), or estimated
    (derived, or inherited from the profile; rule 8).
Nothing here prints or prompts: functions return data, and `say` receives progress lines.
"""
import dataclasses
import datetime
import html
import json
import os
import re
import shutil
import statistics
import time
import urllib.parse

from . import schema, seedpage, webfetch
from .db import GardenError

MARKETPLACES = ("amazon.", "ebay.", "etsy.", "walmart.", "temu.", "aliexpress.")

# What a planting needs from its variety to take its place in the plan: bags, soil, plants per bag (#454).
PLANNING_COLUMNS = ("bag_size_min_gal", "bag_size_preferred_gal", "root_depth_in", "plants_per_bag")

VARIETY_VALUE_COLUMNS = [column for column in schema.VARIETY_COLS if column not in ("variety", "date_confidence")]
FACT_FOR_COLUMN = {                     # varieties column: the page fact it is taken from
    "days_to_harvest": "days_to_maturity",
    "days_to_germinate": "days_to_germination",
    "planting_depth_in": "planting_depth_in",
    "thin_to_in": "thin_to_in",
    "spacing_in": "spacing_in",
    "indoor_lead_days": "indoor_lead_days",
}
FACTS_CHECKED_FOR_DISAGREEMENT = ("days_to_maturity", "days_to_germination", "planting_depth_in", "thin_to_in")
URL_PATH_WORDS_TO_IGNORE = seedpage.URL_PATH_WORDS_TO_IGNORE


# =========================================================================================== fetching pages
IMAGE_EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}
IMAGES_FOLDER = "images"


def fetch_records(urls, out_folder, pause_seconds=5.0, saved_page=None, saved_page_url=None, use_browser=False,
                  say=print, today=None, with_images=True):
    """Read product pages into record files (<out_folder>/<site-product>.json, the raw page beside it).

    saved_page: a page saved from a browser (for sites that refuse automated requests), with saved_page_url its
    address. Returns the paths of the records written."""
    os.makedirs(out_folder, exist_ok=True)
    pages = []                                  # (url, page html, shop json)
    if saved_page:
        with open(saved_page, encoding="utf-8", errors="replace") as page_file:
            url = saved_page_url or "https://unknown.invalid/" + seedpage.record_file_name(os.path.basename(saved_page))
            pages.append((url, page_file.read(), None))

    for index, url in enumerate(urls):
        if index:
            time.sleep(pause_seconds)
        page = download_page(url, use_browser, say)
        if page is not None:
            pages.append((url, page, shop_json(url)))

    record_paths = []
    for url, page, shop in pages:
        record = seedpage.parse_page(page, url, shop, today=today)
        if not saved_page:
            follow_size_pages(record, page, url, pause_seconds, say)
            follow_weight_endpoint(record, page, url, pause_seconds, say)

        if looks_like_no_product(record):
            say(NO_PRODUCT_NOTE % (url, url))
            continue
        path = os.path.join(out_folder, seedpage.record_file_name(url) + ".json")
        if with_images:
            save_product_images(record, out_folder, seedpage.record_file_name(url), pause_seconds, say,
                                saved_page=saved_page)
        with open(path, "w", encoding="utf-8") as record_file:
            json.dump(record, record_file, indent=1, ensure_ascii=False)
        if page and not saved_page:
            with open(path[:-len(".json")] + ".html", "w", encoding="utf-8") as page_file:
                page_file.write(page)                   # kept beside the record, to check it or parse it again
        record_paths.append(path)
        say(record_summary(path, record))
    return record_paths


NO_PRODUCT_NOTE = ("no product found on %s: no name, no price, no growing facts. The shop probably sent a challenge or "
                   "placeholder page instead of the product (not worked around). Open it in your browser, save it "
                   "(Webpage, complete or HTML only), then: garden seed fetch --html saved.html --url %s")


def looks_like_no_product(record):
    """True for a record with nothing in it: a short challenge page, a placeholder, an error page (#59)."""
    return not record["product"].get("name") and not record["offers"] and not record["facts"]


def download_page(url, use_browser, say):
    """The page's HTML, or None (with the reason said) when robots.txt forbids it or the site refuses."""
    if not webfetch.allowed(url):
        say("skipped %s: the site's robots.txt asks automated tools not to fetch it. Save the page from your browser "
            "and use: garden seed fetch --html saved.html --url %s" % (url, url))
        return None
    try:
        return webfetch.render(url) if use_browser else webfetch.get(url, say=say)
    except Exception as error:
        say("could not fetch %s: %s" % (url, error))
        if webfetch.is_refusal(error):
            say("   The site is refusing automated requests (common for large retailers). Not worked around: open "
                "the page in your browser, save it (Webpage, HTML only), then: garden seed fetch --html saved.html "
                "--url " + url)
        return None


def shop_json(url):
    """Shopify shops publish each product as JSON at the product URL + '.js'; None for other shops."""
    if not re.search(r"/products/[^/?#]+", url):
        return None
    try:
        time.sleep(1)
        return json.loads(webfetch.get(re.sub(r"[?#].*$", "", url).rstrip("/") + ".js", say=lambda line: None))
    except Exception:
        return None


def follow_size_pages(record, page, url, pause_seconds, say):
    """Shops that show one size's price at a time (Demandware/Salesforce) give each size its own URL (.NN.html):
    read each one when the first page listed fewer prices than sizes."""
    size_links = {label: link for label, link in seedpage.variation_links(page, url).items()
                  if seedpage.SIZE_TEXT.search(label)}
    if len(size_links) < 2 or len(record["offers"]) >= len(size_links):
        return

    product_id = re.search(r"-([0-9A-Za-z]+)\.\d+\.html", url)
    product_id = product_id.group(1) if product_id else ""
    offers = []
    for label, (code, written_label) in size_links.items():
        size_url = re.sub(r"\.\d+\.html", ".%s.html" % code, re.sub(r"[?#].*$", "", url))
        try:
            time.sleep(pause_seconds)
            size_page = webfetch.get(size_url, say=say)
        except Exception as error:
            say("   could not read size page %s: %s" % (size_url, error))
            continue

        size_record = seedpage.parse_page(size_page, size_url)
        priced = [item for item in size_record["offers"] if item["price_usd"] is not None]
        matching = [item for item in priced if re.sub(r"\s+", " ", item["label"]).lower() == label] or priced[:1]
        if not matching:
            continue

        size_offer = dict(matching[0])
        seed_count, weight_g = seedpage.packet_size(label)
        size_offer.update({"label": re.sub(r"\s+", " ", written_label).strip(),
                           "sku": "%s.%s" % (product_id, code) if product_id else code,
                           "seed_count": seed_count or size_offer.get("seed_count"),
                           "weight_g": weight_g or size_offer.get("weight_g")})
        offers.append(size_offer)

    if len(offers) > len(record["offers"]):
        record["offers"] = offers
        record["found_offers_from"] = "one page per size option"


def follow_weight_endpoint(record, page, url, pause_seconds, say):
    """The 'Avg. N seeds/lb' line often shows only once a bulk size is chosen: ask the shop's size endpoint for one
    weight-only size, so weight-only offers get an estimated seed count."""
    if "seeds_per_lb" in record["facts"]:
        return
    for item in record["offers"]:
        if not (item.get("weight_g") and not item.get("seed_count")) or not item.get("sku"):
            continue
        endpoint = re.search(r'data-product="' + re.escape(item["sku"]) + r'"[^>]*?href="([^"]+)"', page or "")
        if not endpoint:
            continue
        try:
            time.sleep(pause_seconds)
            body = webfetch.get(html.unescape(endpoint.group(1)), say=say)
        except Exception as error:
            say("   could not read size data: %s" % error)
            return
        text = html.unescape(re.sub(r"<[^>]+>", " ", body.replace("\\u003c", "<").replace("\\n", " ")))
        seeds_per_lb = seedpage.find_seeds_per_lb(text)
        if seeds_per_lb:
            record["facts"]["seeds_per_lb"] = seeds_per_lb
            record["found"].append("seeds_per_lb")
            seedpage.apply_seed_estimates(record)
        return


def save_product_images(record, out_folder, record_name, pause_seconds, say, saved_page=None):
    """Keep the vendor's product photos with the record (#27): <out_folder>/images/<record_name>/1.jpg ...

    A page saved from a browser brings its images in PAGE_files/: those are used first, without a download. Others are
    downloaded politely (robots.txt of the image host, a pause between images). Each kept photo is listed in the
    record's image_files with its source, vendor, date and credit. They are the vendor's copyrighted photos: for your
    own plan, not committed (data/local is gitignored)."""
    images_folder = os.path.join(out_folder, IMAGES_FOLDER, record_name)
    saved_files = saved_page_files(saved_page)
    kept = []
    for number, image_url in enumerate(record.get("images", []), start=1):
        target_stem = os.path.join(images_folder, str(number))
        file_path = copy_saved_image(image_url, saved_files, target_stem) or \
            download_image(image_url, target_stem, pause_seconds, say)
        if not file_path:
            continue
        kept.append({
            "file": os.path.relpath(file_path, out_folder),
            "source_url": image_url,
            "vendor": record["vendor"]["name"],
            "retrieved": record["retrieved"],
            "credit": "© %s" % record["vendor"]["name"],
        })
    record["image_files"] = kept


def saved_page_files(saved_page):
    """{file name: path} of what a browser saved beside a page ('Page.html' -> 'Page_files/')."""
    if not saved_page:
        return {}
    folder = os.path.splitext(saved_page)[0] + "_files"
    if not os.path.isdir(folder):
        return {}
    return {name: os.path.join(folder, name) for name in os.listdir(folder)}


def copy_saved_image(image_url, saved_files, target_stem):
    """Copy the browser's saved copy of the image, matched by file name; None when there is none."""
    url_name = os.path.basename(urllib.parse.urlsplit(image_url).path)
    url_stem = os.path.splitext(url_name)[0]
    for name, path in saved_files.items():
        if name == url_name or os.path.splitext(name)[0] == url_stem:
            target = target_stem + (os.path.splitext(name)[1].lower() or ".jpg")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(path, target)
            return target
    return None


def download_image(image_url, target_stem, pause_seconds, say):
    """Download one image; None (with the reason said) when robots.txt forbids it, it fails, or it is no image."""
    if not webfetch.allowed(image_url):
        say("   image skipped (robots.txt of %s): %s" % (urllib.parse.urlsplit(image_url).netloc, image_url))
        return None
    try:
        time.sleep(pause_seconds)
        body, _, content_type = webfetch.get_bytes(image_url, say=say)
    except Exception as error:
        say("   could not read image %s: %s" % (image_url, error))
        return None
    extension = IMAGE_EXTENSIONS.get(content_type)
    if not extension:
        say("   not an image (%s): %s" % (content_type, image_url))
        return None
    target = target_stem + extension
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as image_file:
        image_file.write(body)
    return target


def record_summary(path, record):
    options = [(item["label"], item["price_usd"]) for item in record["offers"]]
    return ("%s\n   vendor: %s (%s)  product: %s\n   %d price option(s): %s\n   found: %s\n   NOT found: %s"
            % (path, record["vendor"]["name"], record["vendor"]["domain"], record["product"]["name"], len(options),
               options, ", ".join(record["found"]) or "-", ", ".join(record["missing"]) or "-")
            + ("\n   photos: %d kept of %d found" % (len(record.get("image_files", [])), len(record.get("images", [])))
               if record.get("images") else ""))


def read_record(path):
    """A record from its file; record["_folder"] (not saved) says where its photos' relative paths start."""
    if not os.path.isfile(path):
        raise GardenError("record file not found: %s" % os.path.abspath(path))
    with open(path, encoding="utf-8") as record_file:
        record = json.load(record_file)
    record["_folder"] = os.path.dirname(os.path.abspath(path))
    return record


# ======================================================================================= the crop's profile
@dataclasses.dataclass
class Profile:
    """Generic values for a crop: a '(variety TBD)' row of the varieties table, or an entry of crop_reference.json."""
    kind: str               # "row" or "reference"
    name: str
    values: dict
    sources: dict = dataclasses.field(default_factory=dict)    # {field: where the reference value came from} (#41)

    @property
    def source(self):
        if self.kind == "row":
            return "inherited from '%s' (generic estimate, not on the page)" % self.name
        return "inherited from generic reference '%s' (general horticultural estimate for zone 8b, unverified)" % self.name

    def source_for(self, column):
        """Why a value inherited from this profile is what it is. Inherited values stay "estimated" for the new
        variety (rule 8); when the reference value was itself researched, its source is named."""
        researched = self.sources.get(column)
        if self.kind == "reference" and researched:
            return "inherited from generic reference '%s' (for the crop in general: %s)" % (self.name, researched)
        return self.source

    @property
    def described(self):
        return "%s: %s" % ("varieties row" if self.kind == "row" else "crop_reference.json", self.name)


def researched_sources(reference_crop):
    """{field: source} for the reference values someone looked up (crop_reference.json "provenance", #41)."""
    return {field: entry["source"] for field, entry in (reference_crop.get("provenance") or {}).items()
            if entry.get("provenance") in ("researched", "user") and entry.get("source")}


def load_reference(reference_path):
    try:
        with open(reference_path, encoding="utf-8") as reference_file:
            return json.load(reference_file)
    except (OSError, ValueError):
        return {"aliases_to_rows": {}, "crops": {}}


def normalised(text):
    """'Carrots (variety TBD)' -> 'carrots': lower case, no brackets, letters, digits and apostrophes only."""
    text = re.sub(r"\(.*?\)", "", (text or "").lower())
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]", " ", text)).strip()


def singular(word):
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def first_word(text):
    words = normalised(text).split()
    return singular(words[0]) if words else ""


def profile_search_texts(variety, crop_guess, urls, crop_override=None):
    """The texts tried, in order, to find the crop: an explicit crop, the page's crop, the variety name without its
    cultivar, the variety name, and the category words of the page URLs ('/carrots/napoli' -> 'carrots')."""
    texts = [text for text in (crop_override, crop_guess, re.sub(r"'.*?'", "", variety or ""), variety) if text]
    for url in urls:
        segments = urllib.parse.urlparse(url).path.strip("/").split("/")[:-1]
        texts += [segment.replace("-", " ") for segment in segments
                  if segment and segment not in URL_PATH_WORDS_TO_IGNORE]
    return texts


def missing_planning_values(row):
    """The columns among PLANNING_COLUMNS that a varieties row (or a profile's values) leaves blank (#454)."""
    return [column for column in PLANNING_COLUMNS if row.get(column) in (None, "")]


def resolve_profile(search_texts, varieties, reference, exclude=None):
    """The crop's Profile, or None. For each text: an alias of a varieties row, then a varieties row whose first word
    matches (a '(variety TBD)' row first), then a crop of crop_reference.json."""
    aliases = reference.get("aliases_to_rows", {})
    reference_crops = reference.get("crops", {})
    reference_names = {}
    for crop_name, crop in reference_crops.items():
        reference_names[crop_name] = crop_name
        for alias in crop.get("aliases", []):
            reference_names[alias.lower()] = crop_name

    candidates = [name for name in varieties
                  if name != exclude and not missing_planning_values(varieties[name])]
    for text in search_texts:
        words = normalised(text).split()
        phrase = " ".join(words)
        tries = ([phrase, singular(phrase)] + [" ".join(words[i:i + 2]) for i in range(len(words) - 1)]
                 + words + [singular(word) for word in words])
        for attempt in tries:
            if not attempt:
                continue
            if attempt in aliases and aliases[attempt] in varieties and aliases[attempt] != exclude:
                return Profile("row", aliases[attempt], varieties[aliases[attempt]])

            same_crop = [name for name in candidates if first_word(name) == singular(attempt)]
            generic = [name for name in same_crop if "variety tbd" in name.lower()]
            if (generic or same_crop) and len(attempt) > 2:
                chosen = (generic or same_crop)[0]
                return Profile("row", chosen, varieties[chosen])

            if attempt in reference_names:
                crop_name = reference_names[attempt]
                return Profile("reference", crop_name, dict(reference_crops[crop_name]["values"]),
                               researched_sources(reference_crops[crop_name]))
    return None


# =========================================================================================== applying records
@dataclasses.dataclass
class ApplyReport:
    variety: str
    is_new_variety: bool
    costs_added: int = 0
    cost_cells_corrected: int = 0
    photos_added: int = 0
    variety_written: bool = False
    profile: object = None                  # Profile or None
    from_pages: list = dataclasses.field(default_factory=list)
    derived: list = dataclasses.field(default_factory=list)
    inherited: list = dataclasses.field(default_factory=list)
    not_found: dict = dataclasses.field(default_factory=dict)     # {url: [facts]}
    disagreements: dict = dataclasses.field(default_factory=dict)  # {fact: [values]}
    warnings: list = dataclasses.field(default_factory=list)

    def lines(self):
        lines = ["warning: " + warning for warning in self.warnings]
        lines += ["variety: %s  (%s)" % (self.variety, "new" if self.is_new_variety else "exists"),
                  "seed costs rows added: %d, existing same-day rows corrected: %d value(s)"
                  % (self.costs_added, self.cost_cells_corrected)]
        if self.photos_added:
            lines.append("vendor photos linked to the variety: %d" % self.photos_added)
        if not self.variety_written:
            lines.append("varieties row already exists: left unchanged (--update refreshes it from these pages)")
            return lines
        lines.append("generic profile for values the pages do not give: " + (
            self.profile.described if self.profile else
            "(none found: left blank; pass --base VARIETY or add the crop to crop_reference.json)"))
        lines.append("  from the page(s): " + (", ".join(self.from_pages) or "-"))
        lines.append("  derived: " + (", ".join(self.derived) or "-"))
        lines.append("  inherited from the profile (check these!): " + (", ".join(self.inherited) or "-"))
        for url, facts in self.not_found.items():
            lines.append("  not found on %s: %s" % (url, ", ".join(facts) or "-"))
        for fact, values in self.disagreements.items():
            lines.append("  sources disagree on %s: %s (median used)" % (fact, values))
        return lines


def variety_name(records, name=None):
    """The name for the varieties row: given, else "Crop 'Cultivar'" from the first page."""
    if name:
        return name
    if any(marker in record["vendor"]["domain"] for record in records for marker in MARKETPLACES):
        raise GardenError("Marketplace listings (Amazon etc.) have seller-written titles, so the variety name can't be "
                          "guessed reliably. Pass --name \"Crop 'Cultivar'\".")
    product = records[0]["product"]
    crop = product.get("crop_guess") or ""
    cultivar = product.get("cultivar_guess") or ""
    guessed = "%s '%s'" % (crop, cultivar) if cultivar else crop
    if not guessed:
        raise GardenError("could not work out the variety name; pass --name")
    return guessed


def apply_records(connection, records, reference_path, name=None, base=None, update=False, today=None,
                  data_folder=None):
    """Add the records' vendor, prices, photos and variety to the database, in one transaction. Returns an
    ApplyReport. data_folder: photo paths inside it are stored relative to it, so the garden can move."""
    if not records:
        raise GardenError("no records given")
    today = (today or datetime.date.today()).isoformat()
    variety = variety_name(records, name)
    varieties = read_varieties(connection)
    report = ApplyReport(variety, is_new_variety=variety not in varieties)

    with connection:
        for record in records:
            vendor = ensure_vendor(connection, record, warn=report.warnings.append)
            add_seed_costs(connection, record, variety, vendor, report)
            report.photos_added += add_variety_photos(connection, record, variety, data_folder)

        if report.is_new_variety or update:
            profile = choose_profile(records, variety, base, varieties, reference_path)
            report.warnings += base_warnings(profile, variety, base)
            write_variety(connection, records, variety, profile, report, today)
    return report


def base_warnings(profile, variety, base):
    """Why a base row given with --base can't fill what the plan needs: blanks of its own, or values it took from
    the very variety being applied, a circle (#454)."""
    if base is None or profile is None:
        return []

    warnings = []
    blanks = missing_planning_values(profile.values)
    if blanks:
        warnings.append("base %r has no %s itself, so %r gets none from it: give a base that has them, such as the "
                        "crop's '(variety TBD)' row" % (base, ", ".join(blanks), variety))

    confidence = str(profile.values.get("date_confidence") or "")
    if "'%s'" % variety in confidence:
        warnings.append("base %r was itself filled from %r (%s): the two fill each other in a circle"
                        % (base, variety, confidence))
    return warnings


def read_varieties(connection):
    cursor = connection.execute("SELECT * FROM varieties ORDER BY ord")
    names = [column[0] for column in cursor.description]
    return {row[names.index("variety")]: dict(zip(names, row)) for row in cursor}


def next_ord(connection, table):
    highest = connection.execute("SELECT MAX(ord) FROM %s" % table).fetchone()[0]
    return (highest or 0) + 10


def ensure_vendor(connection, record, warn=None):
    """The vendor's name as the seed_vendors table has it, matched by domain, else by name (with a warning: the
    page's address was unknown or has changed, #290); a new row when there is neither."""
    vendor = record["vendor"]
    row = connection.execute("SELECT vendor FROM seed_vendors WHERE domain = ?", (vendor["domain"],)).fetchone()
    if row:
        return row[0]

    row = connection.execute("SELECT vendor, domain FROM seed_vendors WHERE vendor = ?", (vendor["name"],)).fetchone()
    if row:
        if warn:
            warn("%s is already a vendor, at %s; this page's address is %s. Matched by name: check the page's "
                 "address (--url)." % (row[0], row[1], vendor["domain"]))
        return row[0]
    connection.execute("INSERT INTO seed_vendors (vendor, website, domain, shipping_or_location, notes, first_recorded) "
                       "VALUES (?, ?, ?, NULL, NULL, ?)",
                       (vendor["name"], vendor["website"], vendor["domain"], record["retrieved"]))
    return vendor["name"]


def add_seed_costs(connection, record, variety, vendor, report):
    """One dated seed_costs row per price option. The same option from the same page on the same day is the same
    observation: its row is corrected, not added again."""
    existing = connection.execute(
        "SELECT rowid, sku, packet_label, seed_count, weight_g FROM seed_costs "
        "WHERE variety = ? AND vendor = ? AND source_url = ? AND observed_date = ?",
        (variety, vendor, record["source_url"], record["retrieved"])).fetchall()
    already_matched = set()

    for item in record["offers"]:
        match = next((row for row in existing if row[0] not in already_matched and same_option(row, item)), None)
        in_stock = None if item["in_stock"] is None else ("yes" if item["in_stock"] else "no")

        if match:
            already_matched.add(match[0])
            report.cost_cells_corrected += correct_seed_cost(connection, match[0], item, in_stock)
            continue

        connection.execute(
            "INSERT INTO seed_costs (ord, observed_date, variety, vendor, sku, packet_label, seed_count, weight_g, "
            "price_usd, in_stock, source_url, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (next_ord(connection, "seed_costs"), record["retrieved"], variety, vendor, item["sku"] or None,
             item["label"] or None, item["seed_count"], item["weight_g"], item["price_usd"], in_stock,
             record["source_url"], seed_cost_note(record, item)))
        report.costs_added += 1


def add_variety_photos(connection, record, variety, data_folder):
    """Link the record's kept product photos to the variety (variety_photos); returns how many are new."""
    added = 0
    for photo in record.get("image_files", []):
        file_path = os.path.normpath(os.path.join(record.get("_folder", ""), photo["file"]))
        if not os.path.exists(file_path):
            continue
        if data_folder and file_path.startswith(os.path.abspath(data_folder) + os.sep):
            file_path = os.path.relpath(file_path, data_folder)
        exists = connection.execute("SELECT 1 FROM variety_photos WHERE variety = ? AND file = ?",
                                    (variety, file_path)).fetchone()
        connection.execute("INSERT OR REPLACE INTO variety_photos (variety, file, source_url, vendor, retrieved, credit) "
                           "VALUES (?, ?, ?, ?, ?, ?)", (variety, file_path, photo["source_url"], photo["vendor"],
                                                         photo["retrieved"], photo["credit"]))
        added += 0 if exists else 1
    return added


def variety_photos(connection, data_folder):
    """{variety: [{"file": absolute path, "credit", "vendor", "source_url"}]} for the photos whose files exist."""
    photos = {}
    rows = connection.execute("SELECT variety, file, credit, vendor, source_url FROM variety_photos ORDER BY variety, file")
    for variety, file_path, credit, vendor, source_url in rows:
        absolute = file_path if os.path.isabs(file_path) else os.path.join(data_folder, file_path)
        if os.path.exists(absolute):
            photos.setdefault(variety, []).append({"file": absolute, "credit": credit, "vendor": vendor,
                                                   "source_url": source_url})
    return photos


def same_option(row, item):
    """Is this seed_costs row the same packet option as the offer? The SKU decides when both have one; otherwise the
    label, and the seed count and weight where both give them."""
    _, sku, label, seed_count, weight_g = row
    if sku and item["sku"]:
        return sku == item["sku"]
    if (label or "") != (item["label"] or ""):
        return False
    same_count = not seed_count or not item["seed_count"] or seed_count == item["seed_count"]
    same_weight = not weight_g or not item["weight_g"] or abs(weight_g - item["weight_g"]) < 0.01
    return same_count and same_weight


def correct_seed_cost(connection, rowid, item, in_stock):
    """Write the offer's non-blank values into an existing row; returns how many values changed."""
    current = connection.execute("SELECT sku, packet_label, seed_count, weight_g, price_usd, in_stock FROM seed_costs "
                                 "WHERE rowid = ?", (rowid,)).fetchone()
    new_values = [item["sku"], item["label"], item["seed_count"], item["weight_g"], item["price_usd"], in_stock]
    columns = ["sku", "packet_label", "seed_count", "weight_g", "price_usd", "in_stock"]
    changed = 0
    for column, old_value, new_value in zip(columns, current, new_values):
        if new_value in (None, "") or new_value == old_value:
            continue
        connection.execute("UPDATE seed_costs SET %s = ? WHERE rowid = ?" % column, (new_value, rowid))
        changed += 1
    return changed


def seed_cost_note(record, item):
    listed = "price matched from the page's price range" if item.get("price_matched_by_range") else \
        "price as listed on the page"
    note = listed + "; read by garden seed"
    if "reconstructed" in record.get("retrieved_via", ""):
        note += " (reconstructed record)"
    seeds_per_lb = record["facts"].get("seeds_per_lb")
    if item.get("price_matched_by_range"):
        note += ("; price ESTIMATED: the page gives a range (%s) and two sizes; the lower price is matched to the "
                 "smaller size" % item["price_matched_by_range"])
    if item.get("seed_count_estimated") and seeds_per_lb:
        note += "; seed_count ESTIMATED = weight x avg %s seeds/lb from the page" % format(seeds_per_lb["num"], ",.0f")
    return note


def choose_profile(records, variety, base, varieties, reference_path):
    if base is not None:
        if base not in varieties:
            raise GardenError("base variety %r is not in the varieties table" % base)
        return Profile("row", base, varieties[base])
    search_texts = profile_search_texts(variety, records[0]["product"].get("crop_guess") or "",
                                        [record["source_url"] for record in records])
    return resolve_profile(search_texts, varieties, load_reference(reference_path), exclude=variety)


def write_variety(connection, records, variety, profile, report, today):
    """The varieties row and the provenance of each of its values."""
    values, sources = page_values_over_profile(records, profile, report)
    derive_plants_per_bag(values, sources, profile)

    domains = ", ".join(sorted({record["vendor"]["domain"] for record in records}))
    values["date_confidence"] = "vendor listing (%s, %s)" % (domains, today)
    if profile:
        values["date_confidence"] += "; unlisted fields from '%s'" % profile.name

    columns = ["variety"] + VARIETY_VALUE_COLUMNS + ["date_confidence"]
    row = [variety] + [values.get(column) for column in VARIETY_VALUE_COLUMNS] + [values["date_confidence"]]
    existing_ord = connection.execute("SELECT ord FROM varieties WHERE variety = ?", (variety,)).fetchone()
    ord_value = existing_ord[0] if existing_ord else next_ord(connection, "varieties")
    connection.execute("INSERT OR REPLACE INTO varieties (ord, %s) VALUES (?, %s)"
                       % (", ".join('"%s"' % column for column in columns), ", ".join("?" for _ in columns)),
                       [ord_value] + row)

    connection.execute("DELETE FROM provenance WHERE table_name = 'varieties' AND key = ?", (variety,))
    for column in VARIETY_VALUE_COLUMNS:
        if values.get(column) is None:
            continue
        source = sources[column]
        kind = "researched" if source.startswith("http") else "estimated"
        connection.execute("INSERT INTO provenance (table_name, key, \"column\", provenance, source) "
                           "VALUES ('varieties', ?, ?, ?, ?)", (variety, column, kind, source))

    report.variety_written = True
    report.profile = profile
    report.from_pages = [column for column in VARIETY_VALUE_COLUMNS if sources.get(column, "").startswith("http")]
    report.derived = [column for column in VARIETY_VALUE_COLUMNS if sources.get(column, "").startswith("derived")]
    report.inherited = [column for column in VARIETY_VALUE_COLUMNS
                        if sources.get(column, "").startswith("inherited") and values.get(column) is not None]
    report.not_found = {record["source_url"]: record["missing"] for record in records}


def page_values_over_profile(records, profile, report):
    """({column: value}, {column: source}): the profile's values, replaced by what the pages say."""
    values, sources = {}, {}
    for column in VARIETY_VALUE_COLUMNS:
        values[column] = profile.values.get(column) if profile else None
        sources[column] = profile.source_for(column) if profile else "no source (blank)"

    for column, fact in FACT_FOR_COLUMN.items():
        numbers = fact_numbers(records, fact)
        if numbers:
            values[column] = round(statistics.median(numbers), 3)
            sources[column] = fact_sources(records, fact) + (" (median of %d sources)" % len(numbers)
                                                              if len(numbers) > 1 else "")
    life_cycles = [record["facts"]["annual_perennial"]["value"] for record in records
                   if record["facts"].get("annual_perennial", {}).get("value")]
    if life_cycles:
        values["annual_perennial"] = life_cycles[0]
        sources["annual_perennial"] = fact_sources(records, "annual_perennial")

    for fact in FACTS_CHECKED_FOR_DISAGREEMENT:
        numbers = fact_numbers(records, fact)
        if len(numbers) > 1 and max(numbers) != min(numbers):
            report.disagreements[fact] = numbers
    return values, sources


def fact_numbers(records, fact):
    return [record["facts"][fact]["num"] for record in records
            if fact in record["facts"] and record["facts"][fact].get("num") is not None]


def fact_sources(records, fact):
    return ", ".join(sorted({record["source_url"] for record in records if fact in record["facts"]}))


def derive_plants_per_bag(values, sources, profile):
    """A page that thins wider than the generic crop: fewer plants per bag (same plants per area), and more pounds per
    plant (same yield per bag). Estimates, so labelled 'derived'."""
    thin_to = values.get("thin_to_in")
    if not profile or not isinstance(thin_to, (int, float)) or not sources["thin_to_in"].startswith("http"):
        return
    base_thin_to = profile.values.get("thin_to_in") or 0
    base_plants = values.get("plants_per_bag")
    base_yield = values.get("est_yield_lb_per_plant")
    if not base_thin_to or not isinstance(base_plants, (int, float)) or base_plants <= 0:
        return

    plants = max(1, int(base_plants * (base_thin_to / thin_to) ** 2 + 0.5))
    values["plants_per_bag"] = plants                       # a count: 8, not 8.0, in varieties.csv
    sources["plants_per_bag"] = ("derived: base %g per bag x (base thin-to %g in / %g in)^2, rounded"
                                 % (base_plants, base_thin_to, thin_to))
    if isinstance(base_yield, (int, float)):
        values["est_yield_lb_per_plant"] = round(base_yield * base_plants / plants, 3)
        sources["est_yield_lb_per_plant"] = ("derived: base %g lb/plant x %g/%d so the yield per bag stays the same"
                                             % (base_yield, base_plants, plants))


# ============================================================================================== filling blanks
def fill_blanks(connection, reference_path, variety=None, crop=None, all_rows=False):
    """Fill BLANK values of varieties rows from their crop's generic profile; never overwrites a value.

    Which rows: the named variety; else every row made from a vendor listing (date_confidence 'vendor listing ...');
    with all_rows, every row. Returns [(variety, profile or None, [filled columns], [still blank])]."""
    varieties = read_varieties(connection)
    if variety and variety not in varieties:
        raise GardenError("no variety named %r" % variety)
    page_urls = {}
    for name, url in connection.execute("SELECT variety, source_url FROM seed_costs WHERE source_url IS NOT NULL"):
        page_urls.setdefault(name, set()).add(url)

    chosen = [name for name, row in varieties.items()
              if (variety and name == variety)
              or (not variety and (all_rows or str(row.get("date_confidence") or "").startswith("vendor listing")))]
    reference = load_reference(reference_path)
    results = []
    with connection:
        for name in chosen:
            search_texts = profile_search_texts(name, "", sorted(page_urls.get(name, [])), crop_override=crop)
            profile = resolve_profile(search_texts, varieties, reference, exclude=name)
            if not profile:
                results.append((name, None, [], []))
                continue
            filled, still_blank = fill_one(connection, varieties[name], profile)
            results.append((name, profile, filled, still_blank))
    return results


def fill_one(connection, row, profile):
    filled, still_blank = [], []
    for column in VARIETY_VALUE_COLUMNS:
        if row.get(column) not in (None, ""):
            continue
        value = profile.values.get(column)
        if value is None:
            if column != "indoor_lead_days":
                still_blank.append(column)
            continue
        connection.execute('UPDATE varieties SET "%s" = ? WHERE variety = ?' % column, (value, row["variety"]))
        connection.execute("INSERT OR REPLACE INTO provenance (table_name, key, \"column\", provenance, source) "
                           "VALUES ('varieties', ?, ?, 'estimated', ?)", (row["variety"], column, profile.source_for(column)))
        filled.append(column)

    confidence = row.get("date_confidence") or ""
    if filled and "inherited" not in confidence and "generic" not in confidence:
        note = "blanks filled from %s '%s' (unverified)" % (
            "varieties row" if profile.kind == "row" else "crop_reference.json", profile.name)
        connection.execute("UPDATE varieties SET date_confidence = ? WHERE variety = ?",
                           ((confidence + "; " if confidence else "") + note, row["variety"]))
    return filled, still_blank


# ================================================================================================== renaming
def rename_variety(connection, old_name, new_name):
    """Rename a variety everywhere it is used. Returns {table: rows changed}."""
    varieties = read_varieties(connection)
    if old_name not in varieties:
        raise GardenError("no variety named %r" % old_name)
    if new_name in varieties:
        raise GardenError("a variety named %r already exists" % new_name)

    changed = {}
    with connection:
        changed["varieties"] = connection.execute(
            "UPDATE varieties SET variety = ? WHERE variety = ?", (new_name, old_name)).rowcount
        changed["seed_costs"] = connection.execute(
            "UPDATE seed_costs SET variety = ? WHERE variety = ?", (new_name, old_name)).rowcount
        changed["market_prices"] = connection.execute(
            "UPDATE market_prices SET variety = ? WHERE variety = ?", (new_name, old_name)).rowcount
        changed["provenance"] = connection.execute(
            "UPDATE provenance SET key = ? WHERE key = ? AND table_name IN ('varieties', 'market_prices')",
            (new_name, old_name)).rowcount
        changed["variety_photos"] = connection.execute(
            "UPDATE variety_photos SET variety = ? WHERE variety = ?", (new_name, old_name)).rowcount
        changed["local_data"] = connection.execute(
            "UPDATE local_data SET key = ? WHERE key = ? AND sheet = 'Varieties'", (new_name, old_name)).rowcount
        changed["plantings"] = rename_plantings(connection, old_name, new_name)
        from . import codes
        codes.rename(connection, "variety", old_name, new_name)          # it keeps its short code (#229)
    return changed


def rename_plantings(connection, old_name, new_name):
    """Plantings name the variety in species_variety, alone or as 'Variety — seed' / 'Variety — starts'."""
    rows = connection.execute("SELECT rowid, species_variety FROM plantings WHERE species_variety = ? "
                              "OR species_variety LIKE ?", (old_name, old_name + " — %")).fetchall()
    for rowid, species_variety in rows:
        connection.execute("UPDATE plantings SET species_variety = ? WHERE rowid = ?",
                           (new_name + species_variety[len(old_name):], rowid))
    return len(rows)
