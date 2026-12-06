# garden_plan
a spreadsheet, plus scripts for managing its content, and generating reports, useful for developing a garden work plan.

Zone 8b (Fairburn, GA / metro Atlanta) grow-bag garden plan for 2027.

## Layout
- `garden_plan_2027.ods` - the workbook (LibreOffice Calc): Varieties, Plantings, Market Prices, Seed vendors, Seed costs, Settings, Local data, Budget, Weekly and more.
- `garden_plan_2027_report.pdf` - the generated report (cover, budget and charts, settings, variety summaries, appendices).
- `scripts/` - the reproducible pipeline. Start with `scripts/README.txt`.
  - `build_report.py` rebuilds the workbook stages and the PDF report (LibreOffice + python3-uno, pandas, odfpy, pypdf, playwright/chromium).
  - `seed_ingest.py` reads seed-vendor product pages into Varieties, Seed vendors and Seed costs (`fetch`, `apply`, `add`, `fill`, `rename`); `crop_reference.json` holds generic crop profiles.
  - `local_data.py` keeps your own researched/observed values from being overwritten and installs the pair auto-balance macro.
- `seed_ingest_example/` - example seed-ingest records and saved-page fixtures.

## Notes
- The workbook is a binary `.ods`: git cannot show readable diffs of it, and the Local data tab holds hand-entered research, so keep backups.
- Scripts expect to sit together in one folder; run them from `scripts/` with the workbook path `../garden_plan_2027.ods`.
