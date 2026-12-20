# The desktop client's acceptance tests (#334)

What the desktop window shows, checked by Playwright on the pages `garden serve` makes, in a throwaway garden. The window shows those same pages, so a headless Chromium on the same address sees what a gardener sees.

```
prove -r tests/acceptance/desktop_client/
```

The main suite (`prove tests/acceptance/`) doesn't run them: `prove` goes into folders only with `-r`.

## What's here

| Path | Runs on | Checks |
| --- | --- | --- |
| `0001_pages.t` | any platform | each page loads, with no script error; the Plan page agrees with `garden plant list`; its forms add a variety and record progress; every form field has a label |
| `0002_screenshots.t` | any platform | each page looks as it did, against this platform's baselines |
| `linux/0001_native_window.t` | Linux | the app's own window, through tauri-driver: it opens, titled Garden, and shows the Plan page |
| `windows/0001_native_window.t` | Windows (Git Bash) | the same, with msedgedriver |
| `mac/` | macOS | baselines only: there is no WebDriver for macOS's web view, so its window is checked by hand |
| `desktop.sh` | | the shared set-up: a garden, `garden serve` on a free port, and the helpers below |
| `browser.py` | | Playwright: what each page shows, the forms used as a person would, screenshots |
| `compare.py` | | a screenshot against its baseline, with a picture of what changed |
| `native_window.py` | | the native window over WebDriver, with Python's standard library |

## Screenshot baselines

Each platform keeps its own approved pictures in `PLATFORM/baselines/`, since fonts and the web view differ (WebKitGTK on Linux, WebView2 on Windows, WKWebView on macOS), and from one machine to another.

- **A first run records them.** Look at each `.png`, and commit it if the page is right.
- **A later run compares.** Up to 0.1% of the pixels may differ (anti-aliasing). Past that the check fails, and `NAME.diff.png` beside the baseline shows the new picture faded, with what changed in vermillion.
- **What changes from run to run is masked** (pink in the pictures): date fields, the footer, the throwaway folder's name, and the Health page's list of this machine's details.
- **A change you meant to make:** delete the old `NAME.png`, run again to record the new one, look at it, commit it.

## Before `garden serve` reaches this branch

`garden serve` comes with #101. Until then every check here skips, saying so. To try them now, point `GARDEN` at the prototype's garden (`spike-tauri`):

```
GARDEN=/path/to/spike-tauri/.venv/bin/garden \
    prove -r tests/acceptance/desktop_client/
```

## The native window

- **Linux:** `cargo install tauri-driver`, `sudo apt install webkit2gtk-driver`, the app installed from its `.deb` (`/usr/bin/garden-desktop`, or set `GARDEN_DESKTOP_APP`), and a display (or `xvfb-run prove …`).
- **Windows:** `cargo install tauri-driver`, and `msedgedriver` matching the installed Edge WebView2, on `PATH`.
- **macOS:** not possible with WebDriver; look at the window by hand.
