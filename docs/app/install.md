# Install garden

[Back to the README](../../README.md) · Next: [try garden out for the first time](getting_started.md)

You need: Debian or Ubuntu (other Linux, or macOS, should work but are untested), Python 3.9 or newer and git. No
office suite. About 15 minutes.

**First, check for a different `garden`.** Other programs are called `garden` too (a DevOps tool, a git tool, a
game). Ask the shell, without running it:

```
type -a garden
#   bash: type: garden: not found          <- nothing else is called garden: go ahead
```

If it lists a path, read [When another program is also called garden](different_garden_installed.md) first: it says how to
tell which program that is, and how to keep both. This garden always answers to `garden-plan` too.

**Install** (once):

```
sudo apt install git python3-venv python3-pypdf python3-matplotlib python3-dulwich
git clone https://github.com/hesco/garden_plan.git && cd garden_plan
python3 -m venv --system-site-packages .venv          # --system-site-packages: uses Debian's pypdf and matplotlib
. .venv/bin/activate                                  # your prompt starts with (.venv)
pip install -e .                                      # garden and its Python packages (Textual, for garden docs)
pip install playwright && playwright install chromium # the report prints its pages with Chromium
garden doctor --fix-link                              # puts `garden` and `garden-plan` on your PATH (~/.local/bin)
```

**Making `.venv` again** (it broke, or was made without `--system-site-packages`). `python3 -m venv` makes the
folder itself, so there is nothing to `mkdir`. Leave the old environment first: while your prompt starts with
`(.venv)`, `python3` is the one inside it, and once that is gone you get `.venv/bin/python3: No such file or directory`.

```
deactivate
```

```
rm -rf .venv
```

Then repeat the steps above from `python3 -m venv`. If `deactivate` is not found, open a new terminal instead.

`garden doctor` then lists what is installed: every line `ok`, or `WARN` with the fix. **Check that `garden` runs
this program,** now and in a new terminal:

```
garden doctor | grep '`garden`'
#   ok    the garden command: `garden` on your PATH runs this program (/home/you/garden_plan/.venv/bin/garden)
type -a garden
#   garden is /home/you/garden_plan/.venv/bin/garden       <- while the virtualenv is active
#   garden is /home/you/.local/bin/garden                  <- what a new terminal runs
```

If another program already owns `garden`, `--fix-link` leaves it alone and links only `garden-plan`, and `garden
doctor` says so ("`garden` is left to another program"): use `garden-plan` in place of `garden`
everywhere. That, a `WARN` that names a different program, or another `garden` listed before
`~/.local/bin/garden`: see [When another program is also called garden](different_garden_installed.md).

**Postal-code tables** (once, needs internet, about 60 MB to download, a few minutes). In the same terminal, with
the virtualenv still active, `garden` is this program; in a new terminal where another `garden` comes first, run
`garden-plan site build` instead (and see [the page above](different_garden_installed.md)):

```
garden site build
garden site lookup 30291        # zone 8a, latitude 33.6, last spring frost 03-23 ... (try your own ZIP code)
```

Without them, `garden init` asks for zone and frost dates instead (defaults: [the example site](getting_started.md#the-example-site), Lawrence, KS, 66044).

**Tell us how it went.** Whether garden works on your computer or not, please say so with the
[Works on my platform](https://github.com/hesco/garden_plan/issues/new?template=4_works_on_my_platform.yml) form:
paste what `garden doctor --report` prints (your platform, every version, the checks, and what you've tried; your home
folder shows as `~`), pick how it went, and press Create. Anything more, such as a trouble you hit, goes in an issue of
its own (Something broke, or Ticket). Each report lets us say honestly where garden runs: the command line now,
and the desktop and phone apps when they come.

**Upgrading later:** `garden upgrade check` says whether a newer version is out, and `garden upgrade backup` saves your
garden first (#151).

**Packages** (Debian, Flatpak and others) are planned; their notes are in [docs/dev/Package.md](../dev/Package.md).

**The workbook (optional).** If you'd like to plan in a spreadsheet too, `garden sheet build` makes one, with no
office suite needed: open it in any program that reads `.ods`, such as LibreOffice Calc (`sudo apt install
libreoffice-calc`). Excel gets its own export (#164).
