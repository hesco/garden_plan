Garden plan scripts
===================
The report is `garden report build` (docs/Usage.garden.report.md). History: docs/development_history.md.

Two scripts remain, for reviewing pull requests (#176 moves them into `garden dev`). Plant photos are
`garden images` (docs/Usage.garden.images.md; it replaced scripts/fetch_photos.py, #77).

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
