# Packaging garden: notes

Notes towards installable packages (Linux first, then macOS and Windows; see #23 installer, #36 command link,
#25 GUI). Nothing here is built yet. Claims marked *(verify)* have not been checked against current tool docs.

## The names (#220)

| | name | why |
|---|---|---|
| the package (pip's records, PyPI, Debian, the files pip builds) | **`garden-plan`** | `garden` is taken on PyPI; Debian allows no `_`; PyPI treats `garden-plan` and `garden_plan` as one name (PEP 503), and pip names its files `garden_plan-VERSION…` |
| the command | **`garden`**, and `garden-plan` for it too | `garden-plan` is for a PATH where `garden` is another program (Garden.io's) |
| the Python module | `garden` (`import garden`) | unchanged for now: it collides only inside one environment, and garden has its own |
| a release's tarball (`garden upgrade`, #195) | `garden_plan-VERSION.tar.gz` | as pip names it |

## What a package contains

| Part | Where it comes from | Notes |
|---|---|---|
| the `garden` package (Python) | `garden/` | pure Python, stdlib only at its core |
| the `garden` command | `[project.scripts]` in pyproject.toml | a link on PATH: `garden/launcher.py` (#36) |
| shipped reference data | `data/crops`, `data/seeds`, `data/templates`, `data/manifest.json` | tracked; `garden init` copies it into a new garden |
| site tables | `data/zones/` | **generated, gitignored**: `garden site build` at release time (below); never copied into a garden |
| docs | README.md, docs/app/Usage.md, docs/CONTRIBUTING.md, `docs/`, LICENSE, `data/zones/SOURCES.md` | SOURCES.md carries the data attributions and must ship with the tables |

**Blocker for any wheel-based package:** pyproject.toml packages only `garden/`. `paths.shipped_data()` is
`code_root()/data` sits beside `garden/`, so a non-editable `pip install .` has no reference data and no site
tables. Options: move them under the package (`garden/_data/`) and
declare package data; or keep the layout and ship the whole tree (fpm `-s dir`, Flatpak, a frozen app). Decide this
first; it shapes every format below.

## Version

From `git describe --tags` (garden/version.py; `pep440()` for Python metadata). A package build must run in a git
checkout with tags, or write the version into the tree first (e.g. a generated `garden/_version.py`), since a
tarball or a Flatpak build directory has no `.git`.

## Release build steps (draft)

1. Clean checkout of the tag; `python3 -m unittest discover -s tests` (with LibreOffice) and `tests/acceptance_report.sh`.
2. `garden site build` (network; about 60 MB cached in the user cache folder). Review the printed sample ZIP codes
   and check stations against planthardiness.ars.usda.gov and NOAA. Keep the build log with the release.
3. Freeze the version into the tree.
4. Build each package format from that tree (below). Every format includes `data/zones/` and its SOURCES.md.
5. Smoke test each package in a clean VM or container: `garden doctor`, `garden init --non-interactive`,
   `garden site lookup 66044`, `garden sheet build`, `garden report build`.

Site tables change rarely (NOAA normals: next in 2031; PHZM: roughly a decade; the Census gazetteer yearly, slightly).
A release can reuse the previous build's `data/zones/` when no source changed; SOURCES.md records the build date.

## Runtime dependencies

| Need | For | Debian | Notes |
|---|---|---|---|
| Python >= 3.9 | everything | python3 | tomli on 3.9/3.10 (python3-tomli) |
| LibreOffice + its Python bridge | `sheet build/pull/open` | libreoffice-calc, python3-uno | optional: commands fail with a clear message without it |
| pypdf, matplotlib | `report build` | python3-pypdf, python3-matplotlib | |
| Playwright + Chromium | `report build` (prints the PDF), seed ingest of some vendor pages | not packaged in Debian | optional; large; pip-installed today |
| git | `garden save`, version | git | optional at run time |
| dulwich | the plan's history after every change (#295) | python3-dulwich | optional: without it garden warns once and carries on |

**The UNO constraint.** `uno` comes from LibreOffice's own Python bridge, not from pip. On Debian that is
python3-uno for the system Python, which is why garden's venv uses `--system-site-packages`. On Windows and macOS,
LibreOffice bundles its own Python, and `uno` imports only inside that Python. A package for those platforms
either runs the UNO parts with LibreOffice's Python (a helper process, called from garden's Python) or uses the
odfpy path for sheets (built "both ways", see #10). This is the main cross-platform question.

## Formats

### Debian/Ubuntu .deb (and .rpm) with fpm
- fpm can package a directory tree (`-s dir`) or, I believe, a virtualenv (`-s virtualenv`) *(verify)*; it also builds
  .rpm from the same input. Alternative: dh-virtualenv, the Debian-native way to ship a venv *(verify current status)*.
- Layout: the program in `/opt/garden` or `/usr/lib/garden` (Debian policy prefers the latter for packages;
  `/usr/local` is for the local admin, not packages); the command as `/usr/bin/garden` (a link or a small wrapper).
  `garden/launcher.py` should learn the packaged location so `doctor` does not offer to link into /usr/local.
- The venv must use the system Python with `--system-site-packages` (python3-uno). Depends: python3, python3-venv
  (if the venv is created at install time); Recommends: libreoffice-calc, python3-uno, python3-pypdf, ...
- Building the venv at package-build time ties the package to one Python minor version (paths inside the venv):
  build per distribution release, or create the venv in postinst.

### Flatpak (Linux, any distribution)
- Sandboxed: the gardens folder (`~/Documents/garden_plans`) needs a filesystem permission (`xdg-documents`) or the
  portal; the user cache and config map into `~/.var/app/<id>/`, which `paths` already handles through XDG variables.
- LibreOffice: the host's soffice is not reachable from inside the sandbox in the normal way. Bundling LibreOffice is
  very large; there is a LibreOffice Flatpak, but using it from another app is not straightforward *(verify)*. Likely:
  the Flatpak build uses the odfpy path, or ships without sheet/report features at first.
- Fits best once there is a GUI (#25): Flatpak is for desktop apps (a .desktop file, an icon, an app id).

### Snap, AppImage (Linux)
- Snap: Linux only (across distributions, not across operating systems); confined like Flatpak; needs snapd
  (default on Ubuntu, not on Debian). Flatpak covers the same ground and Briefcase builds it; Snap is not planned.
- AppImage: one self-contained file, no install, no sandbox; the app bundles its own Python. Good for a GUI.

### Cross-OS options
- **PyPI + pipx**: the simplest cross-OS install for the command line (`pipx install garden`), once the wheel
  carries its data. Leaves LibreOffice to the user; `garden doctor` already explains what is missing.
- **conda / conda-forge**: Linux, macOS and Windows from one recipe; packages Python and many scientific
  dependencies (matplotlib, pypdf). LibreOffice is not on conda-forge as far as I know *(verify)*.
- **Nix**: Linux and macOS; reproducible; packages LibreOffice. Small audience among non-technical users.
- **Homebrew**: macOS (and Linux); a formula for the CLI, a cask for a GUI app.
- **Briefcase (BeeWare)**: the likely route. It turns a Python project into native installers: Linux system
  packages (.deb, .rpm, .pkg.tar.zst), Flatpak and AppImage; a .app as .dmg or .pkg on macOS (signed and notarized);
  .msi or .zip on Windows. Configured in pyproject.toml (`[tool.briefcase]`). It is Python-specific: it bundles a
  Python, your app and its pip dependencies (system packages use the distribution's Python). It is not a general
  packager for non-Python projects, though other files (our data/) ride along as app resources. Recent
  releases require a newer Python to run Briefcase (0.4.5 dropped 3.10). Pairs naturally with BeeWare's Toga for the
  GUI (#25), but works with any Python GUI. Debian packages it (python-briefcase in sid). Builds per OS: macOS and
  Windows packages are built on those systems; Linux packages can be built in Docker.
- **PyInstaller**: freezes the app plus Python into a folder or single file per OS; no installer by itself.

### macOS and Windows installers
- macOS: an .app in a .dmg (or a .pkg); signing and notarization for Gatekeeper; data in
  `~/Library/Application Support/garden` (paths.py).
- Windows: an .msi or an Inno Setup .exe, possibly winget; code signing to avoid SmartScreen warnings; program in
  `%LOCALAPPDATA%\Programs\garden`, command on PATH (launcher.py reports the Scripts folder).

## Open questions
1. Which formats first? Proposal: Briefcase for all of them (.deb/.rpm, Flatpak, .dmg, .msi), driven by Jenkins (#38);
   fpm stays the fallback for a quick CLI-only .deb.
2. Move `data/` inside the package, or keep the tree and package it whole?
3. UNO on macOS/Windows: LibreOffice's Python as a helper process, or the odfpy path?
4. Where packaged builds put the command (`/usr/bin`) and how `garden doctor --fix-link` treats a package-managed link.
5. Release automation: our Jenkins (`Jenkinsfile.build_garden_packages`, #38). A job that runs `garden site build`
   needs network and about 60 MB; or the maintainer builds the tables locally and the job reuses them.
6. Data licenses in the package: PRISM's statement ("not the official USDA Plant Hardiness Zone Map"), NOAA and
   Census attribution, all in `data/zones/SOURCES.md`; mention them in the package's copyright file.
