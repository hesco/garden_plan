#!/usr/bin/env bash
# #334: the desktop app's own window on Linux, through tauri-driver: it opens, garden serve answers inside it, and it
# shows the Plan page.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/../desktop.sh"

application=${GARDEN_DESKTOP_APP:-/usr/bin/garden-desktop}
plan 2

[ "$(platform_name)" = linux ] || skip_all 2 "Linux only; this is $(platform_name)"
command -v tauri-driver >/dev/null || skip_all 2 "needs tauri-driver (cargo install tauri-driver) and webkit2gtk-driver"
command -v WebKitWebDriver >/dev/null || skip_all 2 "needs WebKitWebDriver (sudo apt install webkit2gtk-driver)"
[ -x "$application" ] || skip_all 2 "needs the installed app at $application (the .deb), or GARDEN_DESKTOP_APP"
[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] || skip_all 2 "needs a display (or xvfb-run prove ...)"

tauri-driver > "$here/tauri-driver.log" 2>&1 &
driver=$!
trap 'kill $driver 2>/dev/null' EXIT

seen=$("$(desktop_python)" "$here/../native_window.py" "$application" "$here/baselines/native_window.png")

like "$seen" "title: Garden" \
     "The app opens its window, titled Garden"

like "$seen" "heading: Plan" \
     "garden serve answers inside the window, which shows the Plan page"
# By hand: look at linux/baselines/native_window.png, the window as it opened.
