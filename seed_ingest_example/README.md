# seed_ingest_example

Parser fixtures: excerpts of saved vendor product pages (`.html`) and the records they must give (`.json`).
`tests/unit/test_seedpage.py` checks that every page here still gives its record: keep at least one per supported vendor,
and add one when a new vendor is supported or the parser changes (see #5 for the Amazon price bug).

**Excerpts, not pages (#6).** A fixture holds only what the parser reads: the page's title, meta tags, JSON-LD, the
size swatches, quick-facts blocks and size links, and its visible text. Each excerpt was checked to give exactly the
record the whole page gave (the 25 pages went from 14.8 MB to 0.8 MB). Whole vendor pages are not kept: size, and the
vendors' terms.

**The facts live in `data/seeds/`.** The records, without the vendors' marketing descriptions, are shared data in
`data/seeds/records/`; their vendors, dated prices and varieties are in `seeds/vendors.csv`, `seeds/costs.csv` and
`crops/varieties.csv` (`garden seed apply data/seeds/records/NAME.json` puts one in). Your own fetches go to
`data/local/seed_ingest/` (gitignored).

| Vendor | Site | Fixtures |
|---|---|---|
| Baker Creek Heirloom Seeds | rareseeds.com | 15 (`rareseeds-com-*`), `arugula_fixture.html` |
| Johnny's Selected Seeds | johnnyseeds.com | 5 records, 4 pages (`johnnyseeds-com-*`), `johnny_fixture.html`, `hakurei-with-seeds-per-lb.json` |
| Seed Savers Exchange | shop.seedsavers.org | 2 (`shop-seedsavers-org-mizuna-organic-asian-green`, `shop-seedsavers-org-amish-organic-melon`), from pages saved in a browser (#59, #291). SuiteCommerce: the vendor name comes from the title (`og:site_name` is a placeholder), offers from the size buttons, prices matched to them from the page's price range (marked ESTIMATED in the cost note, since the page shows no price per size until a script runs), the Latin name from the SKU block, days to maturity from "21 days baby greens, 40 days mature heads" or a line of its own ("80-90 days"); from the Growing Instructions tab, the depth ("Direct Seed: 1/2\" Deep"), the spacing of hills in feet ("Space hills 6' apart"), the indoor lead ("started indoors 2-3 weeks before last frost") and counts per hill ("Seeds to Hill: 6-8 Seeds", "Thin: To 3-4 Plants", not lengths); seeds per ounce from the JSON-LD description (#291) |
| Victory Seed Company | victoryseeds.com | 1 (`victoryseeds-com-texas-early-grano-502-prr-onion`), from a page saved in a browser (#60). Its structured price options all carry the product's name; the sizes (Packet, 1/4 ounce, 1 ounce, 4 ounces) listed on the page are paired with them in order. Lengths are written in words ("rows spaced twelve to sixteen inches apart"), the description opens with the days ("110 days - "), and the crop is the name's last word when the breadcrumb lists it ("Onions") |
| Ferry-Morse | ferrymorse.com | 1 (`ferrymorse-com-watermelon-sugar-baby-organic-seeds`), the parts the parser reads, from the page as read in a browser (#431); a Shopify store, so `garden seed fetch` also reads its product JSON (`tests/fixtures/ferrymorse_watermelon_sugar_baby_shop.json`) |
| Outsidepride | outsidepride.com | 1 (`outsidepride-com-purslane-golden-html`), the parts the parser reads, from the page as read in a browser (#434); sizes and prices are lines of their own, the price without a `$` |
| Palm Beach Seed Company (on Etsy) | etsy.com | 1 (`etsy-com-good-king-henry-seeds-chenopodium-bonus`), the parts the parser reads, from the listing as read in a browser (#436). On Etsy the shop is the vendor; needs `--name`, as every marketplace does |
| Gaea's Blessing Seeds | gaeasblessing.com | 1 (`gaeasblessing-com-giant-winter-spinach`), saved by @hesco in a browser (#440); a Shopify store. Its growing facts are in sentences: "maturing in about 45 days", "Sow seeds about 1 inch apart in rows that are 12 to 18 inches apart" (a sowing spacing beside the thin-to), "thin them to a final spacing of 4-6 inches"; the Latin name is the last part of the product's name. Also `gaeasblessing-com-dragonfruit` (#450): a schema.org ProductGroup whose variants, Red and White, are its offers; "Seedlings should emerge in 14-30 days"; sown on the surface. And `gaeasblessing-com-passion-fruit` (#450): "Start seeds indoors 6-8 weeks before your last expected frost date". Both are excerpts read from the pages in a browser, 2026-12-20. |
| Amazon (marketplace) | amazon.com | 3 (`amazon-com-*`); needs `--name`, and the page must be saved from a browser (Amazon refuses automated requests) |

The parser is not vendor-specific: it tries the shop's product JSON (Shopify), then schema.org JSON-LD, then labeled
text on the page. "Supported" means a fixture from that vendor is here and parses.

**To add a fixture:** save the product page from your browser, then

    python3 tests/seed_fixture.py PAGE.html URL

It writes `NAME.html` (the excerpt) and `NAME.json` (the record) here, after checking the excerpt parses like the page.
Review the record, then commit both.

**Live pages change.** `python3 tests/live_seed_check.py` (opt-in, needs internet, a few minutes) fetches each
fixture's page the way `garden seed fetch` does and reports where today's page gives no price, fewer price options or
fewer facts than the record. Each such page should become an issue, with the page saved so it can be made a fixture.
