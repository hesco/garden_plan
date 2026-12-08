"""Make a parser fixture from a saved vendor page: an excerpt of only what the parser reads, and the record it gives.

    python3 tests/seed_fixture.py PAGE.html URL [NAME]

writes seed_ingest_example/NAME.html (the excerpt) and NAME.json (the record), after checking that the excerpt
gives exactly the record the whole page gives. Whole vendor pages are not kept in the repository (#6: size, and the
vendors' terms): a fixture holds the page's title, meta tags, JSON-LD, the size swatches, quick-facts blocks and size
links the parser reads, and its visible text.
"""
import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from garden import seedpage                                 # noqa: E402

FIXTURES = os.path.join(ROOT, "seed_ingest_example")
HIDDEN_BLOCK = '<script type="text/x-garden-excerpt">\n%s\n</script>'      # read by the parser's regexes, not shown as text

PARTS_READ_AS_HTML = [
    r'<li[^>]*data-attr-value="[^"]*"[^>]*>.*?</li>',                         # size swatches
    r'<h3 title="[^"]+">(?:(?!<h3 title=).){0,3500}?<h4>.*?</h4>',             # quick-facts blocks
    r'<a[^>]+href="[^"]*\.\d+\.html[^"]*"[^>]*>.*?</a>',                       # links to each size's page
    r'<label[^>]*class="product-views-option-tile-picker[^"]*"[^>]*>.*?</label>',  # SuiteCommerce size tiles
    r'<span[^>]*itemprop="lowPrice".*?itemprop="highPrice"[^>]*>[^<]*</span>',    # SuiteCommerce price range
    r'<span class="custom-pdp-fields-label">[^<]*</span>',                     # SuiteCommerce botanical name
]


def excerpt(page_html):
    """The smallest page that parses like page_html: head parts, the HTML blocks the parser reads, the visible text."""
    text, title, _ = seedpage.visible_text(page_html)
    head = []
    title_tag = re.search(r"<title[^>]*>.*?</title>", page_html, re.S | re.I)
    if title_tag:
        head.append(title_tag.group(0))
    head += re.findall(r"<meta\s[^>]*(?:property|name)=[^>]*>", page_html, re.I)
    head += re.findall(r'<script[^>]+application/ld\+json[^>]*>.*?</script>', page_html, re.S | re.I)

    blocks = []
    for pattern in PARTS_READ_AS_HTML:
        blocks += [match.group(0) for match in re.finditer(pattern, page_html, re.S | re.I)]

    lines = text.split("\n")
    if title and lines and lines[0].strip() == title:          # the title is visible text too: written once, in <head>
        lines = lines[1:]
    body = "\n".join("<p>%s</p>" % html.escape(line, quote=False) for line in lines)
    hidden = HIDDEN_BLOCK % "\n".join(blocks) if blocks else ""
    return "<html><head>\n%s\n</head><body>\n%s\n%s\n</body></html>\n" % ("\n".join(head), body, hidden)


def same_record(first_html, second_html, url):
    first = seedpage.parse_page(first_html, url)
    second = seedpage.parse_page(second_html, url)
    return first == second


def make_fixture(page_path, url, name=None):
    with open(page_path, encoding="utf-8", errors="replace") as page_file:
        page_html = page_file.read()
    small = excerpt(page_html)
    if not same_record(page_html, small, url):
        raise SystemExit("The excerpt of %s does not parse like the whole page; keep the page and report this." % page_path)

    name = name or seedpage.record_file_name(url)
    os.makedirs(FIXTURES, exist_ok=True)
    with open(os.path.join(FIXTURES, name + ".html"), "w", encoding="utf-8") as fixture_page:
        fixture_page.write(small)
    with open(os.path.join(FIXTURES, name + ".json"), "w", encoding="utf-8") as fixture_record:
        json.dump(seedpage.parse_page(page_html, url), fixture_record, indent=1, ensure_ascii=False)
    return len(page_html), len(small)


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        raise SystemExit(__doc__)
    whole, kept = make_fixture(*sys.argv[1:])
    print("excerpt: %d KB of %d KB" % (kept // 1024, whole // 1024))
