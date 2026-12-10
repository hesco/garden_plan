# Install garden

[Back to the README](../README.md) · Next: [try garden out for the first time](getting_started.md)

You need: Debian or Ubuntu (other Linux, or macOS, should work but are untested), Python 3.9 or newer, git, and for
the workbook and report LibreOffice Calc. About 15 minutes.

**Install** (once):

```
sudo apt install git python3-venv libreoffice-calc python3-uno python3-pypdf python3-matplotlib
git clone https://github.com/hesco/garden_plan.git && cd garden_plan
python3 -m venv --system-site-packages .venv          # --system-site-packages: LibreOffice's python3-uno lives there
. .venv/bin/activate                                  # your prompt starts with (.venv)
pip install -e .
pip install playwright && playwright install chromium # the report prints its pages with Chromium
garden doctor --fix-link                              # puts `garden` on your PATH (~/.local/bin or /usr/local/bin)
```

`garden doctor` then lists what is installed: every line `ok`, or `WARN` with the fix.

**Postal-code tables** (once, needs internet, about 60 MB to download, a few minutes):

```
garden site build
garden site lookup 30291        # zone 8a, latitude 33.6, last spring frost 03-23 ... (try your own ZIP code)
```

Without them, `garden init` asks for zone and frost dates instead (defaults: Fairburn, GA).

**Upgrading later:** `garden upgrade check` says whether a newer version is out, and `garden upgrade backup` saves your
garden first (Usage.md 5.9.1).

**Packages** (Debian, Flatpak and others) are planned; their notes are in [Package.md](../Package.md).
