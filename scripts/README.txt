Garden plan scripts
===================
The report is `garden report build` (docs/Usage.garden.report.md). History: docs/development_history.md.

Three scripts remain:

Plant photos (seedling with first true leaves, mature plant, edible part) -- until `garden images` (#77)
  python3 scripts/fetch_photos.py garden_plan_2027.ods [--sleep 5]   # needs internet and pandas; fills ./photos/<crop>/{seedling,plant,edible}.jpg
  garden report build --photos photos/                                # or put them in WORKSPACE/photos or DATA/local/photos
  Source is Wikimedia Commons (open licenses only); credits go to photos/credits.json and are printed small on each
  appendix page. Automatic search can pick a wrong image: look through photos/ and replace any file with your own photo
  of the same name. Missing photos are simply skipped.

  Swapping a photo: delete just that file in photos/<crop>/ and rerun fetch_photos.py. Only that image is searched for
  again; the rejected one is remembered (credits.json "_rejected") and never offered again. Present files cost no
  requests and no pause. Your own photo: save as seedling.jpg / plant.jpg / edible.jpg (.jpeg and .png also work) in
  the crop's folder. --only TEXT limits fetch_photos.py to crops whose name contains TEXT.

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
