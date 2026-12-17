# desktop/: a prototype of the desktop client (Tauri 2)

A window around the pages of `garden serve`, packaged as a `.deb`.

- `src-tauri/`: the window (Rust). It starts the Python half on a free port, shows "Opening your garden…",
  then the garden's pages; it stops the Python half when the window closes.
- `launcher/garden_desktop.py`: the Python half. On a first run it makes a garden (`garden init --yes`), then
  serves it on 127.0.0.1 only.
- `stage_python.sh`: copies the garden package, its shipped data and the launcher into `src-tauri/python/`,
  which the `.deb` installs under `/usr/lib/Garden/python/`.
- `.github/workflows/desktop-deb.yml` builds the `.deb` on GitHub's Linux runner, installs it there, checks the
  Python half serves a first garden, and keeps the `.deb` as a download for 14 days.

The `.deb` uses the system's `python3` (3.11 or newer), as Debian packages do; Windows and macOS builds will
need Python bundled instead.
