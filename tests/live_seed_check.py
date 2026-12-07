"""Check the seed-page parser against the vendors' live pages (opt-in; needs internet; takes a few minutes).

    python3 tests/live_seed_check.py [--sleep SECONDS] [NAME ...]

For every record in seed_ingest_example/ (or the NAMEs given), fetch its page the way `garden seed fetch` does
(robots.txt honoured, honest identification, a pause between pages) and compare what today's page gives with the
stored record: vendor, price options, and which growing facts were found. Prices change and that is not a failure;
a page that now gives no price, fewer price options or fewer facts is, and should become an issue (with the page saved
from a browser, so a fixture can be made with tests/seed_fixture.py).

Exit status: 0 all pages parse as before, 1 at least one page got worse, 2 a page could not be fetched.
"""
import argparse
import glob
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from garden import seed, seedpage                                  # noqa: E402

SAMPLES = os.path.join(ROOT, "seed_ingest_example")


def compare(stored, live):
    """[(level, text)]: 'worse' for losses the parser should be fixed for, 'note' for changes that are just news."""
    findings = []
    if live["vendor"]["name"] != stored["vendor"]["name"]:
        findings.append(("note", "vendor name: %r -> %r" % (stored["vendor"]["name"], live["vendor"]["name"])))

    stored_prices = [item["price_usd"] for item in stored["offers"]]
    live_prices = [item["price_usd"] for item in live["offers"]]
    if not live["offers"] or all(price is None for price in live_prices):
        findings.append(("worse", "no price found (stored: %s)" % stored_prices))
    elif len(live["offers"]) < len(stored["offers"]):
        findings.append(("worse", "%d price option(s), stored %d" % (len(live["offers"]), len(stored["offers"]))))
    elif live_prices != stored_prices:
        findings.append(("note", "prices %s -> %s" % (stored_prices, live_prices)))

    lost = [fact for fact in stored["found"] if fact not in live["found"]]
    gained = [fact for fact in live["found"] if fact not in stored["found"]]
    if lost:
        findings.append(("worse", "facts no longer found: " + ", ".join(lost)))
    if gained:
        findings.append(("note", "facts now found: " + ", ".join(gained)))
    return findings


def check(names, pause_seconds):
    worse = unreachable = 0
    paths = sorted(glob.glob(os.path.join(SAMPLES, "*.json")))
    if names:
        paths = [path for path in paths if os.path.basename(path)[:-len(".json")] in names]

    for index, path in enumerate(paths):
        with open(path, encoding="utf-8") as record_file:
            stored = json.load(record_file)
        url = stored["source_url"]
        if index:
            time.sleep(pause_seconds)
        print(os.path.basename(path))

        page = seed.download_page(url, use_browser=False, say=lambda line: print("   " + line))
        if page is None:
            unreachable += 1
            continue
        live = seedpage.parse_page(page, url, seed.shop_json(url))
        findings = compare(stored, live)
        for level, text in findings:
            print("   %s %s" % ("WORSE" if level == "worse" else "note ", text))
        if not findings:
            print("   ok")
        worse += any(level == "worse" for level, _ in findings)

    print("\n%d page(s): %d got worse, %d could not be fetched." % (len(paths), worse, unreachable))
    return 1 if worse else (2 if unreachable else 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("names", nargs="*", metavar="NAME", help="record names, e.g. rareseeds-com-mint-mountain")
    parser.add_argument("--sleep", type=float, default=5.0, metavar="SECONDS")
    arguments = parser.parse_args()
    sys.exit(check(arguments.names, arguments.sleep))
