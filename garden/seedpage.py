"""Read a seed vendor's product page into a record: vendor, product, price options (offers) and growing facts.

The parser is not vendor-specific. In order it tries the shop's product JSON (Shopify: the product URL + ".js"), the
page's schema.org JSON-LD, size swatches (Demandware/Salesforce shops), and labelled text on the page ("Days to
maturity: 40", "Planting depth 1/4 in" ...). Every record lists what it found and what it did not.

    record = parse_page(page_html, url, shop_json=None)

Stdlib only. seed_ingest_example/ holds saved pages and the records they must give (tests/unit/test_seedpage.py).
"""
import datetime
import html
import html.parser
import json
import re
import urllib.parse

UNICODE_FRACTIONS = {"⅛": .125, "¼": .25, "⅜": .375, "½": .5, "¾": .75, "⅓": .333, "⅔": .667}
GRAMS_PER_UNIT = {"kg": 1000, "g": 1, "gram": 1, "grams": 1,
                  "oz": 28.349523, "ounce": 28.349523, "ounces": 28.349523,
                  "lb": 453.59237, "lbs": 453.59237, "pound": 453.59237, "pounds": 453.59237}
GRAMS_PER_POUND = 453.59237
IMAGES_KEPT = 3
SHOPIFY_IMAGE_WIDTH = 800             # Shopify's CDN serves any width: 800 px is plenty for a report page
MARKETPLACES = ("amazon.", "ebay.", "etsy.", "walmart.", "temu.", "aliexpress.")
FACTS_WANTED = ["days_to_maturity", "days_to_germination", "planting_depth_in", "thin_to_in", "spacing_in",
                "row_spacing_in", "annual_perennial", "sun", "frost_hardy", "sowing_season", "latin_name", "height",
                "seeds_per_lb"]
URL_PATH_WORDS_TO_IGNORE = ("products", "product", "shop", "vegetables", "herbs", "flowers", "fruits", "collections",
                            "seeds", "dp", "gp", "itm", "ip", "p", "listing")

SIZE_TEXT = re.compile(r"(Packet(?:\s*\([^)]*\))?|\d[\d,]*(?:\.\d+)?\s*(?:seeds?|grams?|g|oz|ounces?|lbs?|pounds?|kg)\b"
                       r"(?:\s*\([^)]*\))?)", re.I)
PRICE_TEXT = re.compile(r"\$\s*(\d[\d,]*(?:\.\d{1,2})?)")
RANGE_TAIL = r"(?:\s*(?:-|–|to)\s*(\d+))?"


# ============================================================================================ the whole page
def parse_page(page_html, url, shop_json=None, today=None):
    """The record for one product page. shop_json: the Shopify product JSON when the shop has one."""
    text, title, meta = visible_text(page_html) if page_html else ("", "", {})
    domain = urllib.parse.urlparse(url).netloc.lower().removeprefix("www.")
    products = json_ld_products(page_html) if page_html else []
    shop = shop_json or {}

    record = {"source_url": url, "retrieved": (today or datetime.date.today()).isoformat(), "retrieved_via": "fetch",
              "vendor": {}, "product": {}, "offers": [], "facts": {}, "found": [], "missing": []}

    name = product_name(shop, products, meta, title)
    record["vendor"] = vendor_of(shop, products, meta, title, domain)
    record["product"] = {"name": name.strip(), "description": description_of(shop, products, meta)}
    record["images"] = product_images(shop, products, meta, domain, url)

    record["offers"] = structured_offers(shop, products, name)
    if not record["offers"] or all(offer["price_usd"] is None for offer in record["offers"]):
        record["offers"] = buy_box_offers(page_html or "", text, name) or first_price_in_text(text, name)
    use_richer_offer_lists(record, page_html, text, url)
    label_offers_by_listed_sizes(record, text, name)
    offers_from_size_tiles(record, page_html or "")
    fill_single_offer_seed_count(record, text)

    record["facts"] = facts_from_text(text, page_html)
    if "latin_name" not in record["facts"]:
        add_latin_name_from_product_name(record["facts"], name, text)
    if "seeds_per_lb" not in record["facts"]:          # Seed Savers Exchange gives "±1,100 seeds/oz" only in JSON-LD
        seeds_per_lb = find_seeds_per_lb(record["product"]["description"])
        if seeds_per_lb:
            record["facts"]["seeds_per_lb"] = seeds_per_lb
    apply_seed_estimates(record)
    record["found"] = [fact for fact in FACTS_WANTED if fact in record["facts"]]
    record["missing"] = [fact for fact in FACTS_WANTED if fact not in record["facts"]]
    if not record["offers"] or record["offers"][0]["price_usd"] is None:
        record["missing"].append("price")

    guess_crop_and_cultivar(record, url, text)
    return record


def product_name(shop, products, meta, title):
    return (shop.get("title") or (products[0].get("name") if products else "") or meta.get("og:title")
            or (re.split(r"\s[|–—-]\s", title)[0] if title else ""))


PLACEHOLDER_SITE_NAMES = {"shop scs site"}       # SuiteCommerce's default og:site_name (Seed Savers Exchange, #59)


def vendor_of(shop, products, meta, title, domain):
    site_name = meta.get("og:site_name") or ""
    if site_name.strip().lower() in PLACEHOLDER_SITE_NAMES and title and " - " in title:
        site_name = title.rsplit(" - ", 1)[1].strip()                     # "Mizuna ... - Seed Savers Exchange"
    if not site_name and title and re.search(r"\s[|–—]\s", title):
        site_name = re.split(r"\s[|–—]\s", title)[1].strip()
    brand = ""
    if products:
        brand_value = products[0].get("brand")
        brand = (brand_value.get("name") if isinstance(brand_value, dict) else brand_value) or ""
    name = (site_name or brand or shop.get("vendor") or domain).strip()
    etsy_seller = etsy_shop(meta, title, domain)
    if etsy_seller:
        return etsy_seller
    return {"name": name, "domain": domain, "website": "https://%s" % domain}


ETSY_TITLE_SELLER = re.compile(r"\s-\s([^-]+?)\s-\sEtsy\s*$")
ETSY_SHOP_HANDLE = re.compile(r"\bitem by (\w+)\b")


def etsy_shop(meta, title, domain):
    """On Etsy the vendor is the shop, not Etsy: "... Packet of 30 Seeds - Palm Beach Seed Company - Etsy", sold "by
    PalmBeachSeedCompany" (#436). None elsewhere, or when the page doesn't name the shop."""
    if "etsy." not in domain:
        return None
    seller = ETSY_TITLE_SELLER.search(meta.get("og:title") or title or "")
    handle = ETSY_SHOP_HANDLE.search(meta.get("description") or meta.get("og:description") or "")
    if not seller and not handle:
        return None
    name = seller.group(1).strip() if seller else handle.group(1)
    website = "https://www.etsy.com/shop/%s" % handle.group(1) if handle else "https://%s" % domain
    return {"name": name, "domain": domain, "website": website}


def description_of(shop, products, meta):
    description = (shop.get("description") or (products[0].get("description") if products else "")
                   or meta.get("og:description") or meta.get("description") or "")
    return re.sub(r"<[^>]+>", " ", html.unescape(description)).strip()[:600]


# ============================================================================================ product images
def product_images(shop, products, meta, domain, page_url):
    """Up to 3 URLs of the vendor's own photos of the product (#27): the shop JSON's images, else JSON-LD's
    Product.image, else og:image. None for marketplaces, whose pictures are seller uploads, often not the variety."""
    if any(marker in domain for marker in MARKETPLACES):
        return []

    candidates = list(shop.get("images") or [])
    for product in products:
        candidates += image_values(product.get("image"))
    if not candidates and meta.get("og:image"):
        candidates.append(meta["og:image"])

    images, seen = [], set()
    for candidate in candidates:
        url = absolute_image_url(candidate, page_url)
        if not url:
            continue
        without_query = url.split("?")[0]
        if without_query in seen:
            continue
        seen.add(without_query)
        images.append(url)
        if len(images) == IMAGES_KEPT:
            break
    return images


def image_values(value):
    """schema.org image: a URL, a list of them, or ImageObject(s) with url / contentUrl."""
    if not value:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [value.get("url") or value.get("contentUrl") or ""]
    if isinstance(value, list):
        return [url for item in value for url in image_values(item)]
    return []


def absolute_image_url(url, page_url):
    """An https URL for an image ('//cdn...' and '/path' made absolute); Shopify images asked at 800 px wide."""
    url = (url or "").strip()
    if not url or url.startswith("data:"):
        return None
    url = urllib.parse.urljoin(page_url, url)
    if "/cdn/shop/" in url or "cdn.shopify.com" in url:
        parts = urllib.parse.urlsplit(url)
        query = [(key, value) for key, value in urllib.parse.parse_qsl(parts.query) if key != "width"]
        query.append(("width", str(SHOPIFY_IMAGE_WIDTH)))
        url = urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))
    return url


# ===================================================================================== price options (offers)
def offer(sku, label, price, seed_count, weight_g, in_stock):
    return {"sku": sku, "label": label, "price_usd": price, "seed_count": seed_count, "weight_g": weight_g,
            "in_stock": in_stock}


def structured_offers(shop, products, name):
    """Offers from the shop's product JSON (Shopify variants), else from JSON-LD offers."""
    offers = []
    if shop.get("variants"):
        for variant in shop["variants"]:
            price = variant.get("price")
            price = price / 100 if isinstance(price, int) else money(price)      # Shopify .js prices are in cents
            label = variant.get("title") if variant.get("title") not in (None, "Default Title") else name
            seed_count, weight_g = packet_size(label + " " + (variant.get("public_title") or ""))
            offers.append(offer(variant.get("sku") or "", label, price, seed_count, weight_g, variant.get("available")))

    elif products:
        listed = products[0].get("offers") or []
        listed = listed if isinstance(listed, list) else [listed]
        if listed and listed[0].get("@type") == "AggregateOffer":
            listed = listed[0].get("offers") or listed
        for item in listed:
            seed_count, weight_g = packet_size((item.get("name") or "") + " " + name)
            availability = str(item.get("availability", "")).lower()
            in_stock = ("instock" in availability) if item.get("availability") else None
            offers.append(offer(item.get("sku") or products[0].get("sku") or "", item.get("name") or name,
                                money(item.get("price")), seed_count, weight_g, in_stock))
    return offers


SIZE_LABEL = re.compile(
    r"\b(packet|pkt|(?:\d+\s+)?\d[\d,]*(?:\s*/\s*\d+|\.\d+)?\s*(?:ounces?|oz|grams?|g|pounds?|lbs?|seeds?)|"
    r"(?:\d+\s+)?\d+(?:\s*/\s*\d+)?\s*(?:pound|lb)\s+bulk)\b", re.I)
LISTED_SIZES_WINDOW = 160                   # characters a run of listed size labels may span


def label_offers_by_listed_sizes(record, text, name):
    """Some shops (Victory Seed, #60) name every price option after the product in their structured data and list
    the sizes only on the page ("Choose a variant: Packet 1/4 ounce 1 ounce 4 ounces"). When every offer carries the
    product's name and the page lists exactly as many sizes, in a short run, pair them in order."""
    offers = record["offers"]
    if len(offers) < 2 or any(offer["label"] != name for offer in offers):
        return
    sizes = listed_sizes(text, len(offers))
    if not sizes:
        return
    for offer, size in zip(offers, sizes):
        offer["label"] = size
        seed_count, weight_g = packet_size(size)
        offer["seed_count"] = offer["seed_count"] or seed_count
        offer["weight_g"] = offer["weight_g"] or weight_g
    record["found_offers_from"] = "structured data, sizes from the list on the page"


SIZE_TILE = re.compile(r'class="product-views-option-tile-picker[^"]*"[^>]*>\s*<input[^>]*>\s*([^<]+?)\s*</label>')
PRICE_RANGE = re.compile(r'itemprop="lowPrice"[^>]*data-rate="([\d.]+)".*?itemprop="highPrice"[^>]*data-rate="([\d.]+)"',
                         re.S)


def offers_from_size_tiles(record, page_html):
    """SuiteCommerce shops (Seed Savers Exchange, #59) show sizes as buttons ("Packet 200 seeds", "Bulk 1/2oz") and
    only a price range ("$4.25 to $9.35"); each size's own price comes later, from a script. With exactly two sizes
    and a range, the lower price goes with the first, smaller size: almost always right, but matched, not read, so
    each such offer says so (price_matched_by_range) and the seed cost row is marked ESTIMATED (rule 8)."""
    sizes = [re.sub(r"\s+", " ", label).strip() for label in SIZE_TILE.findall(page_html)]
    price_range = PRICE_RANGE.search(page_html)
    if len(sizes) != 2 or not price_range:
        return
    low, high = float(price_range.group(1)), float(price_range.group(2))
    if low >= high:
        return
    first_sku = record["offers"][0]["sku"] if record["offers"] else ""
    offers = []
    for size, price, sku in ((sizes[0], low, first_sku), (sizes[1], high, "")):
        seed_count, weight_g = packet_size(size)
        matched = offer(sku, size, price, seed_count, weight_g, None)
        matched["price_matched_by_range"] = "%.2f-%.2f" % (low, high)
        offers.append(matched)
    record["offers"] = offers
    record["found_offers_from"] = "size buttons on the page, prices matched to sizes from the page's price range"


def listed_sizes(text, count):
    """The first run of exactly `count` different size labels close together in the page text, or None."""
    matches = list(SIZE_LABEL.finditer(text))
    for start in range(len(matches) - count + 1):
        run = matches[start:start + count]
        if run[-1].end() - run[0].start() > LISTED_SIZES_WINDOW:
            continue
        labels = [re.sub(r"\s+", " ", match.group(0)).strip() for match in run]
        if len(set(label.lower() for label in labels)) != count:
            continue
        after = matches[start + count] if start + count < len(matches) else None
        if after and after.start() - run[-1].end() < 25:
            continue                                     # the run goes on: a longer list, not this one
        return labels
    return None


# Amazon's buy box keeps the price the page shows in embedded JSON: {"desktop_buybox_group_1":[{..."priceAmount":12.99
BUY_BOX_PRICE = re.compile(r'"desktop_buybox_group_1"\s*:\s*\[\s*\{[^\]]*?"priceAmount"\s*:\s*(\d+(?:\.\d+)?)')

# Dollar amounts that are menus and promotions, not the product's price: "Under $10", "Save $5", "$60 off",
# "a $60 Amazon Gift Card", "Pay $0.00 upon approval" (#147).
NOT_A_PRICE_BEFORE = re.compile(r"\b(under|over|below|above|up to|save|spend|orders?|pay)\s*$", re.I)
NOT_A_PRICE_AFTER = re.compile(r"^\s*(off\b|\w*\s*gift card|credit|upon approval|statement credit)", re.I)


def buy_box_offers(page_html, text, name):
    """The buy box's own price, from the JSON the page embeds for it (Amazon), with the packet size near the top."""
    price = BUY_BOX_PRICE.search(page_html)
    if not price:
        return []

    seed_count, weight_g = packet_size(text[:3000])
    return [offer("", name, float(price.group(1)), seed_count, weight_g, None)]


def first_price_in_text(text, name):
    """The first $ amount on the page that is a price, with any SKU and packet size found near the top: the last
    resort. Menu and promotion amounts ("Under $10", "$5 off") are passed over; with none left, no price (#5)."""
    price = None
    for candidate in re.finditer(r"\$\s*(\d+(?:\.\d{2})?)", text):
        words_before = text[max(0, candidate.start() - 20):candidate.start()]
        words_after = text[candidate.end():candidate.end() + 25]
        is_menu_or_promotion = NOT_A_PRICE_BEFORE.search(words_before) or NOT_A_PRICE_AFTER.search(words_after)
        if is_menu_or_promotion or float(candidate.group(1)) == 0:
            continue
        price = candidate
        break
    if not price:
        return []

    sku = re.search(r"\bSKU\s*[:#]?\s*([A-Z0-9\-]+)", text, re.I)
    seed_count, weight_g = packet_size(text[:3000])
    return [offer(sku.group(1) if sku else "", name, float(price.group(1)), seed_count, weight_g, None)]


def use_richer_offer_lists(record, page_html, text, url):
    """Size swatches, or a text list of sizes and prices, win over structured data that shows fewer options."""
    swatches = swatch_offers(page_html, text)
    if len(swatches) > 1 or (swatches and not record["offers"]):
        record["offers"] = swatches
        record["found_offers_from"] = "size swatches on the page"

    text_listed = text_offers(text) if not swatches else []
    if len(text_listed) > len(record["offers"]):
        product_id = product_id_for(text, record["offers"], url)
        codes = variation_codes(page_html, url)
        for listed in text_listed:
            code = codes.get(re.sub(r"\s+", " ", listed["label"]).lower(), "")
            listed["sku"] = "%s.%s" % (product_id, code) if code and product_id else product_id
        record["offers"] = text_listed
        record["found_offers_from"] = "page text (all size options)"


def product_id_for(text, offers, url):
    found = re.search(r"(?:Product ID|Item\s*(?:#|no\.?|number)|SKU)\s*[:#]?\s*([A-Za-z0-9][A-Za-z0-9.\-]*)", text, re.I)
    product_id = found.group(1) if found else (offers[0]["sku"] if offers else "")
    if not product_id:
        from_url = re.search(r"-([0-9A-Za-z]+)\.\d+\.html", url)
        product_id = from_url.group(1) if from_url else ""
    return re.sub(r"\.\d+$", "", product_id)


def fill_single_offer_seed_count(record, text):
    """One offer without a size: take '500 seeds' from the top of the page."""
    for item in record["offers"]:
        if not item["seed_count"] and not item["weight_g"]:
            count = re.search(r"(\d[\d,]*)\s*seeds", text[:4000], re.I)
            if count and len(record["offers"]) == 1:
                item["seed_count"] = int(count.group(1).replace(",", ""))
        if not item["seed_count"] and len(record["offers"]) == 1:
            # "Approximate Seed Count: 8 - 15" beside a packet sold by weight (Ferry-Morse, #431)
            approximate = re.search(r"seed\s+count\s*:\s*(\d[\d,]*)" + RANGE_TAIL, text, re.I)
            if approximate:
                low = approximate.group(1).replace(",", "")
                item["seed_count"] = int(round(midpoint(low, approximate.group(2))))


def swatch_offers(page_html, text):
    """Demandware/Salesforce size swatches: <li data-attr-value=..> ... label ... <span class="value" content="22.60">."""
    offers = []
    packet_seeds = re.search(r"packet\s*:\s*([\d,]+)\s*seeds", text, re.I)
    for swatch in re.finditer(r'<li[^>]*data-attr-value="([^"]*)"[^>]*>(.*?)</li>', page_html or "", re.S | re.I):
        body = swatch.group(2)
        label_html = re.search(r'font-weight-bold">\s*(.*?)\s*</span>', body, re.S)
        price = re.search(r'class="value"[^>]*content="([\d.,]+)"', body)
        sku = re.search(r'data-product="([^"]+)"', body)
        if not label_html or not price:
            continue

        label = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", label_html.group(1)))).strip()
        seed_count, weight_g = packet_size(label)
        if label.lower().startswith("packet") and not seed_count and packet_seeds:
            seed_count = int(packet_seeds.group(1).replace(",", ""))
            label = "%s (%d seeds)" % (label, seed_count)
        offers.append(offer(sku.group(1) if sku else swatch.group(1), label, money(price.group(1)), seed_count,
                            weight_g, stock_word(body, with_hyphens=True)))
    return offers


BARE_PRICE_LINE = re.compile(r"^\s*(\d[\d,]*\.\d{2})\s*$")


def text_offers(text):
    """Every 'size ... $price' pair in the product's own text (stopping where 'you may also like' sections begin)."""
    related = re.search(r"you may also like|recommended|related products|customers also|recently viewed|similar items",
                        text, re.I)
    own_text = text[:related.start()] if related and related.start() > 200 else text
    lines = [line.strip() for line in own_text.split("\n") if line.strip()]

    offers, seen = [], set()
    for index, line in enumerate(lines):
        size = SIZE_TEXT.search(line)
        if not size:
            continue
        before_size = re.sub(r"^(size|sizes|option|options)\s*[:\-]?\s*", "", line[:size.start()], flags=re.I)
        if before_size.strip(" -–•*:|") != "":
            continue

        price = PRICE_TEXT.search(line[size.end():])
        if not price and index + 1 < len(lines) and not SIZE_TEXT.match(lines[index + 1]):
            price = PRICE_TEXT.search(lines[index + 1])
        if not price and index + 2 < len(lines) and re.match(r"add to cart", lines[index + 2], re.I):
            # "5000 Seeds", "4.99", "Add to Cart": a price without its $ (Outsidepride, #434)
            price = BARE_PRICE_LINE.match(lines[index + 1])
        if not price:
            continue

        label = size.group(1).strip()
        amount = money(price.group(1))
        if (label.lower(), amount) in seen or amount is None:
            continue
        seen.add((label.lower(), amount))
        nearby = " ".join(lines[index:index + 3]).lower()
        seed_count, weight_g = packet_size(label)
        offers.append(offer("", label, amount, seed_count, weight_g, stock_word(nearby)))
    return offers


def stock_word(text, with_hyphens=False):
    """False for 'out of stock' / 'sold out', True for 'in stock', None when the text says neither."""
    out_pattern = r"out-of-stock|out of stock|sold out|backorder|unavailable" if with_hyphens else \
        r"out of stock|sold out|backorder|unavailable"
    if re.search(out_pattern, text, re.I):
        return False
    in_pattern = r"in-stock|in stock" if with_hyphens else r"in stock"
    return True if re.search(in_pattern, text, re.I) else None


def variation_codes(page_html, url):
    """Demandware/Salesforce shops link each size to the product URL with another .NN. code: {anchor text: code}."""
    return {label: code for label, (code, _) in variation_links(page_html, url).items()}


def variation_links(page_html, url):
    """{lower-case anchor text: (code, anchor text as written)} for the size links of a Demandware/Salesforce page."""
    stem = re.sub(r"\.\d+\.html.*$", "", re.sub(r"[?#].*$", "", url))
    base = stem.rsplit("/", 1)[-1]
    links = {}
    link = r'<a[^>]+href="([^"]*?' + re.escape(base) + r'\.(\d+)\.html[^"]*)"[^>]*>(.*?)</a>'
    for match in re.finditer(link, page_html or "", re.S | re.I):
        anchor_text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", match.group(3)))).strip()
        if anchor_text:
            links[anchor_text.lower()] = (match.group(2), anchor_text)
    return links


def packet_size(label):
    """(seed count, weight in grams) written in a packet label: '200 seeds' -> (200, None); '1/4 oz' -> (None, 7.087)."""
    label = label or ""
    seed_count = weight_g = None

    count = re.search(r"(\d[\d,]*)\s*(?:seeds?|s\b)", label, re.I)
    if count:
        seed_count = int(count.group(1).replace(",", ""))

    weight = re.search(r"((?:\d+\s+)?\d+\s*/\s*\d+|\d+(?:\.\d+)?)\s*(kg|g|gram|grams|oz|ounce|ounces|lb|lbs|pound|pounds)\b",
                       label, re.I)
    if weight:
        quantity = weight.group(1)
        if "/" in quantity:
            parts = quantity.replace("/", " / ").split()
            slash = parts.index("/")
            whole = float(parts[0]) if slash == 2 else 0.0
            amount = whole + float(parts[slash - 1]) / float(parts[slash + 1])
        else:
            amount = float(quantity)
        weight_g = round(amount * GRAMS_PER_UNIT[weight.group(2).lower()], 3)
    return seed_count, weight_g


def money(value):
    try:
        return round(float(str(value).replace("$", "").replace(",", "")), 2)
    except Exception:
        return None


# ============================================================================================ growing facts
def facts_from_text(text, page_html):
    """{fact: {"text": what the page says, "num" or "value": what it means}} from labelled text on the page."""
    facts = {}

    def number_fact(key, pattern):
        match = re.search(pattern, text, re.I)
        if match:
            upper = match.group(2) if match.lastindex and match.lastindex >= 2 else None
            facts[key] = {"text": match.group(0).strip()[:80], "num": midpoint(match.group(1), upper)}

    number_fact("days_to_maturity", r"days?\s+to\s+(?:maturity|harvest)\s*[:\-]?\s*(\d+)" + RANGE_TAIL)
    if "days_to_maturity" not in facts:
        number_fact("days_to_maturity", r"(\d+)" + RANGE_TAIL + r"\s*days?\s+to\s+(?:maturity|harvest)")
    if "days_to_maturity" not in facts:
        number_fact("days_to_maturity", r"(\d+)" + RANGE_TAIL +
                    r"\s*days?\s+(?:from|after)\s+(?:\w+\s+)?(?:direct[- ]?)?(?:seed|sow|plant)\w*")

    if "days_to_maturity" not in facts:
        add_baby_and_mature_days(facts, text)

    if "days_to_maturity" not in facts:
        # "full-sized plants maturing in about 45 days" (Gaea's Blessing, #440)
        number_fact("days_to_maturity", r"(?:matur\w*|ready\s+(?:for|to)\s+harvest)\s+in\s+"
                    r"(?:about\s+|approximately\s+|roughly\s+)?(\d+)" + RANGE_TAIL + r"\s*days")
    if "days_to_maturity" not in facts:               # Victory Seed opens the description with "110 days - "
        number_fact("days_to_maturity", r"(?m)^\s*(\d+)" + RANGE_TAIL + r"\s*days\s+[-–—]\s")
    germination_time = re.search(r"(?:germ(?:ination)?\s+time|days?\s+to\s+(?:sprout|emerge\w*|germinat\w*))"
                                 r"\s*[:\-]?\s*\n?\s*(\d+" + RANGE_TAIL + r"\s*days)", text, re.I)
    if "days_to_maturity" not in facts:               # Seed Savers Exchange lists "80-90 days" on a line of its own
        number_fact("days_to_maturity", r"(?m)^\s*(\d+)" + RANGE_TAIL + r"\s*days\s*$")
        if germination_time and facts.get("days_to_maturity", {}).get("text") == germination_time.group(1).strip():
            # that line was the germination time's (Outsidepride, #434), not the days to maturity
            del facts["days_to_maturity"]

    # "Days to Sprout", "7-21 days" (Gaea's Blessing's packet, #440)
    number_fact("days_to_germination", r"days?\s+to\s+(?:germinat\w*|sprout|emerge\w*)\s*[:\-]?\s*\n?\s*(\d+)"
                + RANGE_TAIL)
    # "Seedlings should emerge in 14-30 days" (Gaea's Blessing's dragon fruit, #450)
    if "days_to_germination" not in facts:
        number_fact("days_to_germination", r"(?:seedlings?|sprouts?)\s+(?:should\s+|will\s+)?(?:emerge|appear)\s+in\s+"
                    r"(?:about\s+)?(\d+)" + RANGE_TAIL + r"\s*days")
    if "days_to_germination" not in facts:          # "AVERAGE GERM TIME", "14 - 21 days" (Outsidepride, #434)
        number_fact("days_to_germination", r"germ(?:ination)?\s+time\s*[:\-]?\s*(\d+)" + RANGE_TAIL + r"\s*days")
    if "days_to_germination" not in facts:
        number_fact("days_to_germination", r"germinat\w*\s+in\s+(\d+)" + RANGE_TAIL + r"\s*days")
    if "days_to_germination" not in facts:
        weeks = re.search(r"(?:emerge|emergence|germinat\w*)[^\n.]{0,40}?(\d+)\s*(?:-|–|to)\s*(\d+)\s*weeks?", text, re.I)
        if weeks:
            facts["days_to_germination"] = {"text": weeks.group(0).strip()[:80],
                                            "num": midpoint(weeks.group(1), weeks.group(2)) * 7}

    add_length_facts(facts, with_digits_for_number_words(text))
    add_word_facts(facts, text)
    add_quick_facts(facts, quick_facts(page_html))
    if "latin_name" not in facts:
        add_shop_field_latin_name(facts, page_html)

    seeds_apart = re.search(r"seeds?\s+(?:about\s+|approximately\s+)?([\d./⅛¼½¾]{1,6})\s*(?:\"|in\b|inch(?:es)?)\s*apart",
                            text, re.I)
    # "Sow seeds about 1 inch apart", then "thin them to ... 4-6 inches": both (Gaea's Blessing, #440)
    sown_apart = seeds_apart and re.match(r"sow\b", text[max(0, seeds_apart.start() - 4):seeds_apart.start()].strip(),
                                          re.I)
    if (seeds_apart and "spacing_in" not in facts and ("thin_to_in" not in facts or sown_apart)
            and inches(seeds_apart.group(1)) is not None):
        facts["spacing_in"] = {"text": seeds_apart.group(0)[:80], "num": inches(seeds_apart.group(1))}

    seeds_per_lb = find_seeds_per_lb(text)
    if seeds_per_lb:
        facts["seeds_per_lb"] = seeds_per_lb

    add_indoor_lead(facts, text)
    add_hill_counts(facts, text)
    return facts


def add_indoor_lead(facts, text):
    """'Can also be started indoors 2-3 weeks before last frost' (Seed Savers Exchange, #291) -> days ahead."""
    lead = re.search(r"(?:start(?:ed)?|sow(?:n)?)\s+(?:[\w' ]{0,40}?\s)?(?:seeds\s+)?indoors\s+(\d+)" + RANGE_TAIL +
                     r"\s*weeks?\s+before\s+(?:the\s+|your\s+)?(?:average\s+)?(?:last\s+(?:expected\s+)?(?:spring\s+)?frost"
                     r"|end\s+of\s+(?:the\s+)?frost\s+season)", text, re.I)
    if lead:
        facts["indoor_lead_days"] = {"text": lead.group(0).strip()[:80],
                                     "num": whole_if_whole(midpoint(lead.group(1), lead.group(2)) * 7)}


def add_hill_counts(facts, text):
    """'Seeds to Hill: 6-8 Seeds', 'Thin: To 3-4 Plants' (Seed Savers Exchange, #291): counts per hill, not lengths."""
    seeds = re.search(r"seeds\s+(?:to|per)\s+hill\s*:\s*(\d+)" + RANGE_TAIL + r"\s*seeds?", text, re.I)
    if seeds:
        facts["seeds_per_hill"] = {"text": seeds.group(0).strip(), "num": midpoint(seeds.group(1), seeds.group(2))}

    plants = re.search(r"thin\s*:\s*to\s+(\d+)" + RANGE_TAIL + r"\s*plants?", text, re.I)
    if plants:
        facts["plants_per_hill"] = {"text": plants.group(0).strip(), "num": midpoint(plants.group(1), plants.group(2))}


NUMBER_WORDS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                "seventeen eighteen nineteen twenty").split()
NUMBER_WORD = re.compile(r"\b(%s)\b(?=(?:\s+(?:to|or|-)\s+\w+)?\s+(?:inch|inches|feet|foot|seeds?)\b)" % "|".join(NUMBER_WORDS),
                         re.I)


def with_digits_for_number_words(text):
    """'rows spaced twelve to sixteen inches apart' -> 'rows spaced 12 to 16 inches apart' (Victory Seed, #60), so the
    length patterns read lengths written in words. Only words just before a unit change; a fact's text then shows
    the digits."""
    def digits(match):
        return str(NUMBER_WORDS.index(match.group(1).lower()))
    text = NUMBER_WORD.sub(digits, text)
    return NUMBER_WORD.sub(digits, text)             # the first word of "twelve to sixteen" is seen once the second is


def add_baby_and_mature_days(facts, text):
    """'21 days baby greens, 40 days mature heads' (Seed Savers Exchange): days to maturity is the mature figure;
    the baby-greens figure is kept beside it, since a cut-and-come-again crop is picked from then on."""
    mature = re.search(r"(\d+)\s*days?\s+(?:for\s+|to\s+)?(?:mature|full[- ]size)\b[^\n,.;]{0,20}", text, re.I)
    baby = re.search(r"(\d+)\s*days?\s+(?:for\s+|to\s+)?baby\b[^\n,.;]{0,20}", text, re.I)
    if not mature:
        return
    fact = {"text": (baby.group(0) + ", " if baby else "") + mature.group(0), "num": int(mature.group(1))}
    if baby:
        fact["baby"] = int(baby.group(1))
    facts["days_to_maturity"] = fact


def add_length_facts(facts, text):
    """Planting depth, thin-to, spacing and row spacing, in inches."""
    # a decimal point inside a number ("0.5\"", Ferry-Morse #431) isn't the end of the sentence
    depth = (re.search(r"(?:planting|sowing|seed)\s+depth\s*[:\-]?\s*((?:[^\n.;]|(?<=\d)\.(?=\d)){1,40})", text, re.I)
             or re.search(r"(?:sow|plant)\w*\s+(?:seeds?\s+)?([^\n.;]{0,12}?(?:\d|[⅛¼⅜½¾])[^\n.;]{0,10}?"
                          r"(?:inch|in\b|\"|cm|mm))[^\n.;]{0,20}deep", text, re.I))
    if not depth:                                        # "Direct Seed: 1/2" Deep" (Seed Savers Exchange, #291)
        depth = re.search(r"direct\s+seed\s*:\s*([^\n]{1,15}?(?:\"|inch|in\b))\s*deep", text, re.I)
    if depth and inches(depth.group(1)) is not None:
        facts["planting_depth_in"] = {"text": depth.group(0).strip()[:80], "num": inches_midpoint(depth.group(1))}
    elif re.search(r"depth\s*:?\s*\n?\s*[^\n]{0,30}\b(?:do not cover|don't cover|surface sow)", text, re.I):
        # "DEPTH", "Press gently into soil but do not cover": sown on the surface (Outsidepride, #434)
        surface = re.search(r"depth\s*:?\s*\n?\s*([^\n]{0,60})", text, re.I)
        facts["planting_depth_in"] = {"text": surface.group(0).strip()[:80], "num": 0}
    elif re.search(r"sprinkle\s+them\s+on\s+the\s+surface[^\n]{0,120}?\bdo\s+not\s+cover\b", text, re.I):
        # "Sprinkle them on the surface of the soil. ... do not cover them, as they need light" (dragon fruit, #450)
        surface = re.search(r"sprinkle\s+them\s+on\s+the\s+surface[^\n]{0,120}?\bdo\s+not\s+cover\b", text, re.I)
        facts["planting_depth_in"] = {"text": surface.group(0).strip()[:80], "num": 0}

    # "thin them to a final spacing of 4-6 inches apart" (Gaea's Blessing, #440)
    thin = re.search(r"thin(?:ned)?\s+(?:the\s+|them\s+)?(?:plants?\s+|seedlings?\s+)?to\s+"
                     r"(?:about\s+|a\s+final\s+spacing\s+of\s+)?([^\n.;,]{1,28}?(?:inch|in\b|\"|cm))", text, re.I)
    if not thin:                                         # "Thin: 6-12" Apart" (Seed Savers Exchange)
        thin = re.search(r"thin\s*:\s*(\d[^\n.;]{0,10}?(?:inch|in\b|\"))\s*apart", text, re.I)
    if thin and inches(thin.group(1)) is not None:
        facts["thin_to_in"] = {"text": thin.group(0).strip()[:80], "num": inches_midpoint(thin.group(1))}

    spacing = re.search(r"(?:plant\s+)?spac(?:e|ed|ing)\s*[:\-]?\s*(?:plants?\s+)?([^\n.;,]{1,16}?(?:inch|in\b|\"|cm))\s*apart",
                        text, re.I)
    if spacing and inches(spacing.group(1)) is not None and "thin_to_in" not in facts:
        facts["spacing_in"] = {"text": spacing.group(0).strip()[:80], "num": inches(spacing.group(1))}

    labelled = re.search(r"plant\s+spacing\s*[:\-]?\s*(\d[\d./]*(?:\s*(?:-|–|to)\s*\d[\d./]*)?\s*(?:inch(?:es)?|in\b|\"))",
                         text, re.I)
    if labelled and "spacing_in" not in facts and "thin_to_in" not in facts and inches(labelled.group(1)) is not None:
        # "PLANT SPACING", "9 - 12 inches" (Outsidepride; Baker Creek's Plant Spacing too, #434)
        facts["spacing_in"] = {"text": labelled.group(0).strip()[:80], "num": inches_midpoint(labelled.group(1))}

    hills = re.search(r"space\s+(?:the\s+)?(?:hills|mounds|plants)\s+(\d+(?:\.\d+)?)" + RANGE_TAIL +
                      r"\s*(?:'|ft\b|feet|foot)\s+apart", text, re.I)
    if hills and "spacing_in" not in facts and "thin_to_in" not in facts:   # "Space hills 6' apart" (#291)
        facts["spacing_in"] = {"text": hills.group(0).strip()[:80],
                               "num": whole_if_whole(midpoint(hills.group(1), hills.group(2)) * 12)}

    in_rows_feet = re.search(r"(\d+)" + RANGE_TAIL + r"\s*(?:'|ft\b|feet|foot)\s+apart\s+in\s+rows", text, re.I)
    if in_rows_feet and "spacing_in" not in facts and "thin_to_in" not in facts:   # "5' apart in rows" (Ferry-Morse, #431)
        facts["spacing_in"] = {"text": in_rows_feet.group(0).strip()[:80],
                               "num": whole_if_whole(midpoint(in_rows_feet.group(1), in_rows_feet.group(2)) * 12)}

    rows_feet = re.search(r"rows?\s+(?:approximately\s+|about\s+|roughly\s+)?(\d+)" + RANGE_TAIL +
                          r"\s*(?:'|ft\b|feet|foot)\s+apart", text, re.I)
    if rows_feet:                                        # "keeping rows approximately 6' apart" (Ferry-Morse, #431)
        facts["row_spacing_in"] = {"text": rows_feet.group(0).strip()[:80],
                                   "num": whole_if_whole(midpoint(rows_feet.group(1), rows_feet.group(2)) * 12)}

    rows = (re.search(r"rows?\s+(?:spaced\s+|that\s+are\s+)?(\d+)" + RANGE_TAIL + r"\s*(?:inches|in\b|\")\s*apart", text, re.I)
            or re.search(r"rows?\s+apart\s*:\s*(\d+)" + RANGE_TAIL + r"\s*(?:inches|in\b|\")", text, re.I))
    if rows and "row_spacing_in" not in facts:
        facts["row_spacing_in"] = {"text": rows.group(0).strip()[:80], "num": midpoint(rows.group(1), rows.group(2))}


def add_word_facts(facts, text):
    """Life cycle, sun, frost hardiness, sowing season, Latin name and height."""
    life_cycle = re.search(r"life\s*cycle\s*[:\-]?\s*(annual|perennial|biennial)", text, re.I)
    if not life_cycle:                                # "SEASON", "Annual" (Outsidepride, #434)
        life_cycle = re.search(r"(?m)^\s*season\s*:?\s*\n\s*(annual|perennial|biennial)\s*$", text, re.I)
    if life_cycle:
        facts["annual_perennial"] = {"text": life_cycle.group(0).strip()[:60], "value": life_cycle.group(1).lower()}

    sun = re.search(r"\b(full sun(?:\s*(?:to|/|-)\s*(?:partial|part)\s+shade)?|partial shade|part shade|full shade)",
                    text, re.I)
    if sun:
        facts["sun"] = {"text": sun.group(1)}

    frost = re.search(r"frost[\s-]*(?:hardy|tolerant)\s*[:\-]?\s*(yes|no)?", text, re.I)
    if frost:
        facts["frost_hardy"] = {"text": frost.group(0).strip(), "value": (frost.group(1) or "yes").lower()}

    season = re.search(r"(?:sowing|planting)\s+(?:season|time|dates?)\s*[:\-]?\s*([^\n]{1,120})", text, re.I)
    if season:
        facts["sowing_season"] = {"text": season.group(1).strip()}

    latin = re.search(r"(?:latin|botanical|scientific)\s+name\s*[:\-]?\s*([A-Z][a-z]+\s+[a-z\-]+"
                      r"(?:\s+(?:var|subsp)\.\s+[a-z\-]+)?)", text, re.I)
    if not latin:                                     # "Purslane Golden (Portulaca Oleracea Sativa) - " (Outsidepride, #434)
        # not "Spinach Seeds (Bloomsdale Long Standing) - ": a marketplace title's cultivar
        latin = re.search(r"(?<!seeds )(?<!seed )\(([A-Z][a-z]+\s+[A-Za-z][a-z\-]+(?:\s+[A-Za-z][a-z\-]+)?)\)\s+[-–—]\s",
                          text, re.I)
    if latin:
        name = latin.group(1).strip()
        facts["latin_name"] = {"text": name[0] + name[1:].lower()}

    height = re.search(r"(?:plant\s+)?height\s*[:\-]?\s*(\d+(?:\s*(?:-|–|to)\s*\d+)?\s*(?:inches|in\b|\"|cm|ft|feet))",
                       text, re.I)
    if height:
        facts["height"] = {"text": height.group(1)}


LATIN_IN_NAME = re.compile(r"\(([A-Z][a-z]+\s+[a-z][a-z\-]+(?:\s+(?:var|subsp)\.\s+[a-z\-]+)?)\)", re.I)


LATIN_LAST_IN_NAME = re.compile(r"\s[-–—]\s([A-Z][a-z]+\s[a-z][a-z\-]+)\s*$")


def add_latin_name_from_product_name(facts, name, text=""):
    """"Good King Henry Seeds (Chenopodium bonus-henricus) Packet of 30" (Palm Beach Seed Company on Etsy, #436);
    "Spinach Seeds - Giant Winter Spinach - Spinacia oleracea", the name also on the page (Gaea's Blessing, #440)."""
    latin = LATIN_IN_NAME.search(name or "")
    if not latin:
        last = LATIN_LAST_IN_NAME.search(name or "")
        named_again = last and (text or "").replace(name, "").count(last.group(1)) > 0
        latin = last if named_again else None
    if latin:
        found = latin.group(1).strip()
        facts["latin_name"] = {"text": found[0].upper() + found[1:].lower()}


SHOP_FIELD_LATIN = re.compile(r'class="custom-pdp-fields-label">\s*([A-Z][a-z]+ [a-z\-]+'
                              r'(?: (?:var|subsp)\. [a-z\-]+)?)\s*<')


def add_shop_field_latin_name(facts, page_html):
    """SuiteCommerce shows the botanical name as a bare custom field next to the SKU ('Brassica rapa')."""
    found = SHOP_FIELD_LATIN.search(page_html or "")
    if found:
        facts["latin_name"] = {"text": found.group(1)}


def quick_facts(page_html):
    """Johnny's quick-facts blocks: <h3 title="Days To Maturity">...</h3> ... <h4>38 days</h4> -> {label: value}."""
    found = {}
    block = r'<h3 title="([^"]+)">((?:(?!<h3 title=).){0,3500}?)<h4>(.*?)</h4>'
    for match in re.finditer(block, page_html or "", re.S):
        value = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", match.group(3)))).strip()
        if value:
            found.setdefault(match.group(1).strip().lower(), value)
    return found


def add_quick_facts(facts, quick):
    """Quick-facts blocks are the shop's own labels: they win over text found elsewhere on the page."""
    if quick.get("days to maturity"):
        days = re.search(r"(\d+)" + RANGE_TAIL, quick["days to maturity"])
        if days:
            facts["days_to_maturity"] = {"text": "Days To Maturity: " + quick["days to maturity"],
                                         "num": midpoint(days.group(1), days.group(2))}
    if quick.get("life cycle"):
        cycle = re.search(r"annual|perennial|biennial", quick["life cycle"], re.I)
        if cycle:
            facts["annual_perennial"] = {"text": "Life Cycle: " + quick["life cycle"], "value": cycle.group(0).lower()}
    if quick.get("latin name"):
        facts["latin_name"] = {"text": quick["latin name"]}
    if quick.get("hybrid status"):
        facts["hybrid_status"] = {"text": quick["hybrid status"]}


def find_seeds_per_lb(text):
    """'Avg. 181,650 seeds/lb' (or per oz, g, kg) -> {"text", "num": seeds per pound}."""
    match = re.search(r"([\d,]{3,})\s*seeds?\s*(?:/|per)\s*(lb|lbs|pound|oz|ounce|g|gram|kg)\b", text or "", re.I)
    if not match:
        return None
    seeds = float(match.group(1).replace(",", ""))
    return {"text": match.group(0).strip(),
            "num": round(seeds / GRAMS_PER_UNIT[match.group(2).lower()] * GRAMS_PER_POUND)}


def apply_seed_estimates(record):
    """Weight-only offers get an ESTIMATED seed count = weight x the page's average seeds per pound (flagged)."""
    seeds_per_lb = record["facts"].get("seeds_per_lb")
    if not seeds_per_lb:
        return
    seeds_per_gram = seeds_per_lb["num"] / GRAMS_PER_POUND
    for item in record["offers"]:
        if not item.get("seed_count") and item.get("weight_g"):
            item["seed_count"] = int(round(item["weight_g"] * seeds_per_gram))
            item["seed_count_estimated"] = True


# ============================================================================================ crop and cultivar
def guess_crop_and_cultivar(record, url, text=""):
    """'Arugula Seeds, Wild Rocket' -> crop Arugula, cultivar Wild Rocket. A name that is only the cultivar
    ('Napoli') takes its crop from the URL's category ('/carrots/napoli')."""
    product = record["product"]
    product["name"] = re.sub(r"^\s*amazon\.com\s*:\s*", "", product["name"], flags=re.I)
    name = re.sub(r"\s*[|–—]\s*.*$", "", product["name"])
    name = re.sub(r"\b(organic|heirloom|seeds?|seed packet)\b", "", name, flags=re.I)
    name = re.sub(r"\(\s*\)", "", name).strip()            # "Mizuna Asian Green (Organic)" leaves "()"
    parts = [part.strip(" ,-") for part in re.split(r",|\s[-–—]\s", name) if part.strip(" ,-")]
    # the packet's size isn't part of the name: "Watermelon, Sugar Baby Organic Seeds, 1.9g" (Ferry-Morse, #431)
    parts = [part for part in parts if not PACKET_SIZE_PART.match(part)] or parts
    # "Spinach Seeds - Giant Winter Spinach - Spinacia oleracea": the Latin name isn't the cultivar (#440)
    latin = (record["facts"].get("latin_name") or {}).get("text", "")
    parts = [part for part in parts if part.lower() != latin.lower()] or parts
    product["crop_guess"] = parts[0] if parts else ""
    product["cultivar_guess"] = ", ".join(parts[1:])
    crop_word = " " + product["crop_guess"].lower()
    if product["cultivar_guess"].lower().endswith(crop_word) and len(parts) == 2:
        # "Giant Winter Spinach" under crop Spinach: cultivar Giant Winter
        product["cultivar_guess"] = product["cultivar_guess"][:-len(crop_word)]

    if len(parts) == 1 and split_crop_named_last(product, parts[0], text):
        return
    if len(parts) == 1 and split_crop_by_common_name(product, parts[0], text):
        return

    categories = [segment for segment in urllib.parse.urlparse(url).path.strip("/").split("/")[:-1]
                  if segment and segment not in URL_PATH_WORDS_TO_IGNORE]
    if categories and parts and not parts[1:]:
        category = re.sub(r"s$", "", categories[0].replace("-", " ")).strip()
        if category and category.lower() not in product["crop_guess"].lower():
            product["cultivar_guess"] = product["crop_guess"]
            product["crop_guess"] = category.title()


def split_crop_by_common_name(product, name, text):
    """'Watermelon Sugar Baby' with 'Common Name: Watermelon' on the page (Ferry-Morse, #431) -> crop Watermelon,
    cultivar Sugar Baby. True when it split the name."""
    common = re.search(r"(?m)^\s*common\s+name\s*:\s*([^\n]+?)\s*$", text or "", re.I)
    if not common:
        return False
    crop = common.group(1)
    if not name.lower().startswith(crop.lower() + " "):
        return False
    product["crop_guess"] = name[:len(crop)]
    product["cultivar_guess"] = name[len(crop):].strip()
    return True


PACKET_SIZE_PART = re.compile(r"^\d[\d.,]*\s*(?:mg|g|grams?|oz|ounces?|seeds?|ct)\.?$", re.I)


def split_crop_named_last(product, name, text):
    """'Texas Early Grano 502 PRR Onion' with 'Onions' on a line of its own (the shop's breadcrumb, Victory Seed #60)
    -> crop Onion, cultivar Texas Early Grano 502 PRR. True when it split the name."""
    words = name.split()
    if len(words) < 2:
        return False
    crop = words[-1]
    if not re.search(r"(?m)^\s*%s(?:s|es)?\s*$" % re.escape(crop), text or "", re.I):
        return False
    product["crop_guess"] = crop
    product["cultivar_guess"] = " ".join(words[:-1])
    return True


# ============================================================================================ text helpers
class _VisibleText(html.parser.HTMLParser):
    """The text a reader sees, with line breaks at block elements; also the <title> and <meta> values."""
    BLOCK_TAGS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "table", "ul", "ol",
                  "dt", "dd", "td", "th"}
    HIDDEN_TAGS = ("script", "style", "noscript", "svg")

    def __init__(self):
        super().__init__()
        self.pieces, self.hidden_depth, self.title, self.meta, self.in_title = [], 0, "", {}, False

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if tag in self.HIDDEN_TAGS:
            self.hidden_depth += 1
        if tag == "title":
            self.in_title = True
        meta_name = attributes.get("property") or attributes.get("name")
        if tag == "meta" and meta_name and attributes.get("content"):
            self.meta[meta_name.lower()] = attributes["content"]
        if tag in self.BLOCK_TAGS:
            self.pieces.append("\n")

    def handle_endtag(self, tag):
        if tag in self.HIDDEN_TAGS:
            self.hidden_depth = max(0, self.hidden_depth - 1)
        if tag == "title":
            self.in_title = False
        if tag in self.BLOCK_TAGS:
            self.pieces.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if not self.hidden_depth:
            self.pieces.append(data)


def visible_text(page_html):
    """(visible text, title, {meta name: content})."""
    reader = _VisibleText()
    reader.feed(page_html)
    text = html.unescape("".join(reader.pieces))
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip(), reader.title.strip(), reader.meta


def json_ld_products(page_html):
    """Every schema.org Product object in the page's JSON-LD scripts (also inside @graph and lists). A page with no
    Product but a ProductGroup (Gaea's Blessing's dragon fruit, #450) gives the group, its variants as offers."""
    products = []
    groups = []
    for script in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', page_html, re.S | re.I):
        try:
            data = json.loads(script.group(1))
        except Exception:
            continue
        pending = [data]
        while pending:
            item = pending.pop()
            if isinstance(item, list):
                pending += item
            elif isinstance(item, dict):
                if item.get("@graph"):
                    pending += item["@graph"]
                types = item.get("@type") if isinstance(item.get("@type"), list) else [item.get("@type")]
                if "Product" in types:
                    products.append(item)
                elif "ProductGroup" in types and item.get("hasVariant"):
                    groups.append(product_from_group(item))
    return products or groups


def product_from_group(group):
    """A schema.org ProductGroup (Shopify's newer themes: Gaea's Blessing's dragon fruit, #450) as one Product whose
    offers are its variants, each with its own SKU and name ("... - Red", "... - White")."""
    variants = [variant for variant in group["hasVariant"] if isinstance(variant, dict)]
    offers = []
    for variant in variants:
        variant_offer = variant.get("offers") or {}
        variant_offer = variant_offer[0] if isinstance(variant_offer, list) and variant_offer else variant_offer
        offers.append(dict(variant_offer, sku=variant.get("sku") or "", name=variant.get("name") or "",
                           gtin=variant.get("gtin") or ""))
    product = {key: value for key, value in group.items() if key not in ("hasVariant", "@type")}
    product["@type"] = "Product"
    product["offers"] = offers
    product["image"] = [variant.get("image") for variant in variants if variant.get("image")]
    return product


def inches(text):
    """The first length in a text, in inches (cm and mm converted); None when there is none."""
    text = text or ""
    match = re.search(r"(\d+)\s+(\d+)\s*/\s*(\d+)|(\d+)\s*/\s*(\d+)|(\d+(?:\.\d+)?)\s*([⅛¼⅜½¾⅓⅔])?|([⅛¼⅜½¾⅓⅔])", text)
    if not match:
        return None
    if match.group(1):
        value = int(match.group(1)) + int(match.group(2)) / int(match.group(3))          # 1 1/2
    elif match.group(4):
        value = int(match.group(4)) / int(match.group(5))                                # 3/4
    elif match.group(6):
        value = float(match.group(6)) + (UNICODE_FRACTIONS[match.group(7)] if match.group(7) else 0)
    else:
        value = UNICODE_FRACTIONS[match.group(8)]

    unit = text[match.end():match.end() + 12].lower().lstrip()
    if unit.startswith(("cm", "centim")):
        value /= 2.54
    elif unit.startswith(("mm", "millim")):
        value /= 25.4
    return whole_if_whole(round(value, 3))


def inches_midpoint(text):
    """'1/4-1/2 inch' -> 0.375, the middle of the range; a single length as inches()."""
    text = text or ""
    low = inches(text)
    if low is None:
        return None
    upper = re.search(r"(?:-|–|—|\bto\b)\s*(\d+\s+\d+\s*/\s*\d+|\d+\s*/\s*\d+|\d+(?:\.\d+)?[⅛¼⅜½¾]?|[⅛¼⅜½¾])", text)
    if upper:
        high = inches(upper.group(1))
        if high is not None and high >= low:
            return whole_if_whole(round((low + high) / 2, 3))
    return whole_if_whole(low)


def midpoint(low, high):
    """The middle of 'low-high', or low when there is no high; a whole number stays whole (110, not 110.0), so the
    varieties table shows it as the page did."""
    low = float(low)
    middle = (low + float(high)) / 2 if high else low
    return whole_if_whole(middle)


def whole_if_whole(number):
    return int(number) if number is not None and float(number).is_integer() else number


SAVED_FROM = re.compile(r"<!--\s*saved from url=\(\d+\)(https?://[^\s>]+?)\s*-->", re.IGNORECASE)


def saved_from_url(page_html):
    """The address a browser wrote into a page it saved ("<!-- saved from url=(0047)https://... -->"), or None."""
    found = SAVED_FROM.search(page_html[:4096])
    return found.group(1) if found else None


def record_file_name(url):
    """rareseeds.com/products/arugula-wild-rocket -> 'rareseeds-com-arugula-wild-rocket' (no extension)."""
    parts = urllib.parse.urlparse(url)
    name = parts.netloc.removeprefix("www.") + "-" + parts.path.strip("/").split("/")[-1]
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "record"
