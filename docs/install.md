# Install garden

[Back to the README](../README.md) · Next: [try garden out for the first time](getting_started.md)

You need: Debian or Ubuntu (other Linux, or macOS, should work but are untested), Python 3.9 or newer and git. No
office suite. About 15 minutes.

**Install** (once):

```
sudo apt install git python3-venv python3-pypdf python3-matplotlib
git clone https://github.com/hesco/garden_plan.git && cd garden_plan
python3 -m venv --system-site-packages .venv          # --system-site-packages: uses Debian's pypdf and matplotlib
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

**The workbook (optional).** If you'd like to plan in a spreadsheet too, `garden sheet build` makes one. Today it
writes the file with LibreOffice, so install `sudo apt install libreoffice-calc python3-uno` (the venv above already
sees python3-uno). #97 removes that need; then any program that reads `.ods` will do, and Excel gets its own export (#164).
