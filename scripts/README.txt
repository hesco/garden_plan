Garden plan report builder (legacy)
===================================
The report is now `garden report build` (garden/report/, no LibreOffice; Usage.md 5.8). These scripts are the old
pipeline, run by `garden report build --legacy` until they are retired (#56 phase 6).

Debian setup (once):
  sudo apt install libreoffice-calc python3-uno python3-pandas python3-odf python3-pypdf python3-venv
  python3 -m venv --system-site-packages .venv && . .venv/bin/activate
  pip install playwright && playwright install chromium
  python3 -c "import uno, pandas, odf, pypdf, playwright"     # prints nothing if all is well

Run (any version of your plan .ods; the original, or one the scripts already processed):
  python3 build_report.py my_plan.ods out/
Produces out/garden_plan_2027.ods (print-ready) and out/garden_plan_2027_report.pdf.

Notes
- Starts its own LibreOffice with a throw-away profile and a free port, so a LibreOffice window you have open is unaffected.
- Ranges (Plan rows, Weekly/Budget tables, chart area) are detected from the workbook.
- It expects the sheet names Read me, Columns, Settings, Plan, Weekly, Budget, Plan headers on row 4 (species_variety in A4),
  and Budget's weekly table header ("week_start" in column A). Charts are titled top-to-bottom: bags in use, food crops in harvest, projected harvest.
- Keep the five .py files together in one folder.

---- Added 2026-11-29 ----
Extra dependency: python3-matplotlib (Debian), which also pulls in Pillow.

New steps in build_report.py
  add_plantings.py  removes asparagus-seed rows, adds sweet corn, soft-neck garlic and salsa plantings (all disabled, bags_to_plant = 0).
  make_images.py    one anticipated-harvest chart per variety with an enabled planting.
  insert_images.py  stores the charts and photos on a "Plant images" tab. The tab is kept in the .ods but left out of the PDF.

Plant photos (seedling with first true leaves, mature plant, edible part)
  python3 scripts/fetch_photos.py garden_plan_2027.ods [--sleep 5]   # needs internet; --sleep = seconds between requests; fills ./photos/<crop>/{seedling,plant,edible}.jpg
  python3 scripts/build_report.py garden_plan_2027.ods out [PHOTODIR]
  Source is Wikimedia Commons (open licences only); credits go to photos/credits.json and are printed small on each appendix page.
  Automatic search can pick a wrong image: look through photos/ and replace any file with your own photo of the same name.
  Missing photos are simply skipped.

Stale lock files: if a build was interrupted, delete the .~lock.*# files in the output folder before rerunning.

Swapping a photo: delete just that file in photos/<crop>/ and rerun fetch_photos.py. Only that image is searched for again,
the rejected one is remembered (credits.json "_rejected") and never offered again. Present files cost no requests and no pause.
Your own photo: save as seedling.jpg / plant.jpg / edible.jpg (.jpeg and .png also work) in the crop's folder.
In the appendix each photo is shown in an equal-width tile 120 px high, scaled to fill and centre-cropped, so pre-crop your own if the subject is off-centre.
--only TEXT limits fetch_photos.py to crops whose name contains TEXT.

Report order (build_report.py): cover, contents, Budget (tables + charts), Appendix A (variety summaries), then Read me, Columns, Settings, Plan, Weekly.
Cover and contents come from build_front.py; "Page N of M" is stamped on the merged PDF by stamp_pages.py (cover excluded).
The "Plant images" tab stays in the .ods as image storage and is never printed.
All of these must sit in one folder: gp_common, build_front, stamp_pages, make_images, insert_images, print_setup, build_appendix, build_report, local_data, add_market_prices, add_fm_placeholder (fetch_photos is separate).

---- Varieties / Plantings split (2026-11-29) ----
split_varieties.py (new, runs inside build_report.py after apply_changes) turns the old Plan tab into
  Varieties  one row per crop: every crop fact (spacing, bag sizes, days to germinate/harvest, hardiness, sun, yield per plant ...). Edit a crop here, once.
  Plantings  the planner (old Plan tab, renamed): one row per planting step. Crop facts are lookups into Varieties; the cold-soil / short-day model stays here.
Per-planting differences (days_to_harvest, harvest_window_days, indoor_lead_days) go in the *_override columns at the far right of Plantings.
The split is lossless: every Plan column, and the Weekly and Budget numbers, were compared before and after and are identical.
After the first run, use out/garden_plan_2027.ods as your working file from now on (it contains the split). Re-running on it is safe: split, add_plantings and apply_changes detect that they have already run.
To add a crop: add a row on Varieties, then plantings on Plantings. A planting whose crop is missing from Varieties shows #N/A.
Report order: cover, contents, Budget, Settings, Appendix A (variety summaries), B Read me, C Columns, D Plantings, E Weekly. Varieties and Plant images tabs are not printed.
Files that must sit together now also include split_varieties.py.

---- Market Prices (2026-11-29) ----
add_market_prices.py (new; runs after split_varieties) adds the 'Market Prices' tab, one row per crop keyed to Varieties:
  <channel>_price_usd and <channel>_unit_lb (blue inputs), <channel>_usd_per_lb (formula), <channel>_source, for channel = wholesale, retail, farmers_market; plus price_notes.
It seeds the first values from market_prices_seed.json (must sit beside the scripts). After the first run the workbook is the master: edit prices in the tab.
Uses of the prices: Plantings gets price_*_per_lb and est_value_*_usd (far right); Budget gets a 'Projected harvest value' block and three weekly value columns;
the cover and each Appendix A page show the values. A crop with no price counts as $0; the share of harvest that has a price is shown so channels can be compared fairly.
Sources: wholesale = USDA AMS Atlanta Terminal Market reports AJ_FV020 / AJ_FV030; retail = USDA National Retail Report (FVWRETAIL); farmers market = SC and KY survey proxies (no Atlanta series exists).
Future idea (not built): refresh wholesale and retail from the USDA AMS Market News (MARS) API, which publishes these same reports.
The Market Prices tab is stored in the .ods and not printed.
Files that must sit together now also include add_market_prices.py and market_prices_seed.json.


FARMERS-MARKET PLACEHOLDERS (add_fm_placeholder.py, runs after add_market_prices.py; must sit beside build_report.py)
 Where a crop has a wholesale price but no farmers-market price, Market Prices gets a PLACEHOLDER = mean(farmers-market / wholesale) x wholesale.
 The mean uses only crops with real data for both (placeholders and 'priced as' mirror rows are excluded). Stats block is at Market Prices U4:V9.
 Plantings gains price_farmers_market_basis and soil_gal; Budget gains a placeholder-share row and revenue per gallon of soil.
 Reports: placeholders are orange italic ('~' on the Appendix A index); Appendix A index has a 'Farmers mkt $ per gal soil' column.
 To replace a placeholder, type the real farmers-market price on Market Prices.

LOCAL DATA, IN-GROUND PLANTINGS, PAIR AUTO-BALANCE (local_data.py; must sit beside build_report.py)
 build_report runs: local_data.py setup -> capture (first, on your input) ... -> apply (last, before images).
 * 'Local data' tab: rows (sheet, key, column, value, type, source, recorded, status) are re-applied to their cells on every
   build and win over regenerated defaults. Covers Varieties, Market Prices, Settings and Plantings inputs
   (bags_to_plant, status, planted_date_actual, *_override).
 * Edit the workbook freely: at the next build, anything you changed since the previous build is added to Local data
   (source = 'edited in workbook': replace it with the seed packet / observation). You can also type rows there directly.
   The previous build's values are kept on the hidden 'Local baseline' tab; the first build only creates the baseline.
   local_data.csv (beside the output) is a copy; if the tab is ever empty, the csv beside the input restores it.
 * Plantings: status (planned / in ground / harvesting / done) and planted_date_actual (replaces the calculated start /
   transplant / sow date of that row; dates downstream follow). Variety pages show IN GROUND.
 * Pair auto-balance: a Basic macro stored in the workbook (library GardenPairs). Entering bags_to_plant > 0 on one row of a
   start-indoors/transplant pair sets the partner to the same value. Needs macros enabled for the file
   (Tools > Options > Security > Macro Security > Medium and choose Enable Macros, or add the folder to Trusted Locations).
   Zeroing a row does not zero the partner; pair_check still flags unbalanced pairs.

SEED INGEST: replaced by `garden seed` (2026-12-07, #46; Usage.md 5.4). seed_ingest.py fetch still works and calls it;
apply/add/fill/rename now write the database through `garden seed`, not the workbook. The notes below describe the old script.
SEED INGEST (seed_ingest.py; standalone, not a build_report stage; fetch needs only python3, apply needed soffice + python3-uno)
 python3 seed_ingest.py fetch URL [URL...] [--out DIR, default data/local/seed_ingest/; files from the old ./seed_ingest are moved there] [--sleep 5]   -> one JSON record per URL (found / NOT found lists)
 python3 seed_ingest.py fetch --html saved_page.html --url URL                 (page saved from your browser)
 python3 seed_ingest.py apply garden_plan_2027.ods new.ods record.json [more.json] [--name "Arugula 'Wild Rocket'"] [--base "Arugula (variety TBD)"] [--update]
 New tabs: 'Seed vendors' (vendor, website, domain, ..., costs_recorded) and 'Seed costs' (observed_date, variety, vendor, sku,
 packet_label, seed_count, weight_g, price_usd, usd_per_1000_seeds, usd_per_oz, in_stock, source_url, notes, latest_for_vendor);
 each cost row has exactly one vendor, many cost rows per variety; both columns are drop-down validated. Neither tab is printed.
 New Varieties row: page value > median across several pages > base row (generic row of the crop); plants_per_bag and
 est_yield_lb_per_plant re-derived from a different thin-to; every cell's source is on the Local data tab. No Plantings are created.
 Use the resulting .ods as the input of the next build_report run.
 UPDATE: 'apply WORKBOOK.ods REC.json ...' now edits the workbook IN PLACE (previous version kept as WORKBOOK.before-ingest.ods; close the
 file in LibreOffice first). 'add URL... --workbook WORKBOOK.ods' = fetch + apply in one step. Editing the JSON is optional (corrections only).
 Pages listing several sizes/prices (e.g. Johnny's 'Packet (750 seeds)', '5,000 seeds', ...) give one Seed costs row per option.
 Re-importing an edited record: run 'apply WORKBOOK.ods record.json' again. Cost rows for the same variety + vendor + page + day and the same SKU or
 label are corrected in place; options not yet in the sheet are added; a later day adds a new dated observation. Nothing needs deleting first.
 The Varieties row is left alone unless --update. fetch also keeps the raw page (.html) beside each record, and for shops that list each size as its
 own page (.NN.html) it reads every size page.
 seeds/lb: if the page gives 'Avg. N seeds/lb' (/oz, /g), weight-only offers get an ESTIMATED seed_count (orange italic, noted on Seed costs) so usd_per_1000_seeds works.
 FILLING GAPS: apply/add now pick a generic profile automatically (crop name, URL category and aliases, e.g. Napoli -> Carrots, Joi Choi -> Bok choy):
   1) the workbook's '(variety TBD)' row for the crop, else 2) crop_reference.json (28 crops with no row yet: turnip, radish, pea, beans, brassicas,
   chard, leek, parsnip, eggplant, peppers, winter squash, melon, herbs ...; general horticultural estimates for 8b grow bags - NOT looked up per crop, unverified).
   Precedence per cell: value on the page > derived > generic profile > blank. Inherited cells are orange italic and say so on the Local data tab.
   'fill WORKBOOK.ods' fills the BLANK cells of rows already imported (never overwrites); --variety/--crop to target one; 'rename' fixes a variety name everywhere.
   crop_reference.json lives in data/crops/ (a copy beside seed_ingest.py is used if that one is missing); extend it (aliases + values) as you verify crops from packets or Extension sheets.

---- Removed: add_plantings, apply_changes, split_varieties (2026-12-07) ----
These three one-time steps changed workbooks from before the Varieties/Plantings split. Every workbook `garden sheet build`
makes already has their result (the template), so in build_report.py they only copied the file three times. They are
gone; build_report.py now needs a workbook with the Varieties/Plantings layout (add_market_prices.py says so otherwise).
Checked: on the workbook from `garden sheet build`, and on tests/fixtures/garden_plan_2027.ods, the old and the new
pipeline give identical workbooks (every cell) and identical report text on all 58 pages, apart from the build time.

Trying a pull request -- garden-try
  scripts/garden-try 123          # PR #123's code in /tmp/garden-try-123-XXXX: its own git worktree, venv and HOME,
                                  # with the 2027 fixture garden loaded (--empty: a new garden from `garden init`)
  bash --rcfile /tmp/garden-try-123-XXXX/env     # the shell it prints: `garden` there is the PR's
  scripts/garden-try --clean      # afterwards: removes every try folder, worktree and try-* branch
  Nothing of yours is touched. It uses the clone it lives in (GARDEN_REPO overrides); to run it from anywhere:
  ln -s "$PWD/scripts/garden-try" ~/bin/garden-try

