# seed_ingest_example

Saved vendor product pages (`.html`) and the records `scripts/seed_ingest.py fetch --html` parses from them (`.json`).
These are what the seed-page parser is checked against: keep at least one per supported vendor, and add one when a
new vendor is supported or a parser change is made (see #5 for the Amazon price bug).

Your own fetches do not go here: `seed_ingest.py fetch` writes to `data/local/seed_ingest/` (gitignored).

| Vendor | Site | Samples |
|---|---|---|
| Baker Creek Heirloom Seeds | rareseeds.com | 15 (`rareseeds-com-*`), `arugula_fixture.html` |
| Johnny's Selected Seeds | johnnyseeds.com | 5 records, 4 pages (`johnnyseeds-com-*`), `johnny_fixture.html`, `hakurei-with-seeds-per-lb.json` |
| Seed Savers Exchange | shop.seedsavers.org | 1 (`shop-seedsavers-org-*`) |
| Victory Seed Company | victoryseeds.com | 1 record, **page not saved yet**: save the product page from a browser and add it |
| Amazon (marketplace) | amazon.com | 3 (`amazon-com-*`); needs `--name`, and the page must be saved from a browser (Amazon refuses automated requests) |

The parser is not vendor-specific: it tries the shop's product JSON (Shopify), then schema.org JSON-LD, then labelled
text on the page. "Supported" means a saved page from that vendor is here and parses.

To add a sample: save the product page from your browser, then
`python3 scripts/seed_ingest.py fetch --html PAGE.html --url URL --out seed_ingest_example`, review the JSON, commit both.
