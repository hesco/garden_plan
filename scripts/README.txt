Garden plan scripts
===================
The report is `garden report build` (garden/report/, no LibreOffice; Usage.md 5.8). The old LibreOffice pipeline that
lived here (build_report.py and its stages: local_data, add_market_prices, add_fm_placeholder, make_images,
insert_images, print_setup, build_appendix, build_front, stamp_pages, gp_common) was deprecated in 0.29.0 and removed
after it (#56 phase 6). Its last report of the 2027 fixture is kept as values in
tests/fixtures/legacy_report_values_2027.json, which tests/acceptance_report.sh checks the new report against.

Three scripts remain:

Plant photos -- a wrapper for `garden images fetch` (#29, #77; Usage.md 5.8)
  python3 scripts/fetch_photos.py [--only TEXT] [--sleep 5]    # same as: garden images fetch; kept for a release or two
  You pick each photo: `garden images search VARIETY` lists open-licence Wikimedia Commons candidates, `garden images
  add VARIETY seedling|plant|edible URL` downloads the one you chose with its credit. `images fetch` only downloads
  again the photos credits.json records (a fresh clone, say), honouring robots.txt. Your own photo, saved as
  seedling / plant / edible .jpg/.jpeg/.png in the variety's folder under data/local/photos/, always wins.

Seed ingest -- a wrapper for `garden seed` (#46; Usage.md 5.4)
  python3 scripts/seed_ingest.py fetch URL [URL...]            same as: garden seed fetch URL ...
  python3 scripts/seed_ingest.py fetch --html saved.html --url URL
  apply / add / fill / rename write the database through `garden seed`, not a workbook.

Trying a pull request -- garden-try
  scripts/garden-try 123          # PR #123's code in /tmp/garden-try-123-XXXX: its own git worktree, venv and HOME,
                                  # with the 2027 fixture garden loaded (--empty: a new garden from `garden init`),
                                  # then its shell: the prompt starts (try #123) and `garden` there is the PR's
  exit                            # back to your own shell, venv and all
  scripts/garden-try 123          # again: back into the same try, no setup (--new: a fresh one)
  scripts/garden-try --clean      # afterwards: removes every try folder, worktree and try-* branch
  Every try shell shares one history (~/.garden_try_history), saved after each command and kept by --clean.
  Run it from your venv: the try also sees that venv's packages (Playwright, for `garden report build`).
  Nothing of yours is touched. It uses the clone it lives in (GARDEN_REPO overrides); to run it from anywhere:
  ln -s "$PWD/scripts/garden-try" ~/bin/garden-try
