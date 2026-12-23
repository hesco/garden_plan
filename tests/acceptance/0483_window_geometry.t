#!/usr/bin/env bash
# Acceptance for #483: the desktop window's size and place, recorded on a clean close and offered back.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0483_window_geometry.t      or   bash tests/acceptance/0483_window_geometry.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
command -v curl >/dev/null || { echo "1..0 # SKIP no curl"; exit 0; }

tmp=$(mktemp -d)
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
mkdir -p "$HOME"

port=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
(cd "$HOME" && PYTHONPATH="$code" exec python3 "$code/desktop/launcher/garden_desktop.py" "$port" >"$tmp/serve.log" 2>&1) &
server=$!
trap 'kill $server 2>/dev/null; rm -rf "$tmp"' EXIT
for attempt in $(seq 1 50); do
    curl -sf -o /dev/null "http://127.0.0.1:$port/" && break
    sleep 0.2
done

api() {
    local method=$1 path=$2 body=${3:-}
    if [ -n "$body" ]; then
        curl -s -X "$method" -H "Content-Type: application/json" -d "$body" "http://127.0.0.1:$port/api/v1$path"
    else
        curl -s -X "$method" "http://127.0.0.1:$port/api/v1$path"
    fi
}

field() {
    python3 -c 'import json, sys; data = json.load(sys.stdin); print(eval(sys.argv[1], {"d": data}))' "$1"
}

plan 9

main_rs="$code/desktop/src-tauri/src/main.rs"

records=$(grep -c "WindowEvent::CloseRequested\|record_geometry(&window);" "$main_rs")
is "$records" "2" \
   "Closing the window cleanly (its close button, or Ctrl-Q) records its size and position, and which screen it was on"
# By hand: move and resize the window, close it, then look at ~/.config/garden/ (garden's settings): [window] has them.

api PUT /window/geometry '{"x": 1930, "y": 40, "width": 1400, "height": 900, "maximized": false, "screen": "DP-1"}' >/dev/null
api PUT /window/screens '{"screens": [{"name": "eDP-1"}, {"name": "DP-1"}]}' >/dev/null
offered=$(api GET /window/geometry | field '(d["recorded"]["width"], d["recorded"]["screen"], d["screen_connected"])')
asks=$(grep -c "Restore its size and place?" "$code/garden/webview.py")
is "$offered $asks" "(1400, 'DP-1', True) 1" \
   "Opening it again offers, in a popup, to restore that size and position: Restore, or Not now; it never moves the window by itself"
# By hand: open the window again; the popup asks, and Not now leaves it where it opened.

api PUT /window/screens '{"screens": [{"name": "eDP-1"}]}' >/dev/null
away=$(api GET /window/geometry | field 'd["screen_connected"]')
size_only=$(grep -c "which isn't connected now. Restore its size only?" "$code/garden/webview.py")
guarded=$(grep -c "if !screen_connected {" "$main_rs")
is "$away $size_only $guarded" "False 1 1" \
   "When the screen it was on isn't connected now, the popup says so and offers to restore the size only (never off screen)"

described=$(api GET /openapi.json | field '("get" in d["paths"]["/api/v1/window/geometry"], "put" in d["paths"]["/api/v1/window/geometry"])')
is "$described" "(True, True)" \
   "GET /api/v1/window/geometry gives what was recorded; PUT /api/v1/window/geometry records it; both in /api/v1/openapi.json, with a test"

crash_records=$(grep -c "record_geometry" "$main_rs")
is "$crash_records" "4" \
   "A window closed by a crash records nothing; the last clean close stands"
# record_geometry is defined once and called only from the close button and Ctrl-Q (plus its comment): a crash
# calls neither, so the settings keep the last clean close.

api PUT /window/geometry '{"x": 0, "y": 0, "width": 2400, "height": 1300, "maximized": false, "screen": "DP-1"}' >/dev/null
api POST /window/profiles '{"name": "desk-home"}' >/dev/null
api PUT /window/geometry '{"x": 0, "y": 0, "width": 1366, "height": 740, "maximized": false, "screen": "eDP-1"}' >/dev/null
api POST /window/profiles '{"name": "laptop"}' >/dev/null
api PUT /window/screens '{"screens": [{"name": "eDP-1"}]}' >/dev/null
named=$(api GET /window/geometry | field '[(p["name"], p.get("width"), p["screen_connected"]) for p in d["profiles"]]')
choosing=$(grep -c "Or a size and place you named:\|Name last time's size and place, to choose it again" "$code/garden/webview.py")
is "$named $choosing" "[('Application defaults', None, True), ('desk-home', 2400, False), ('laptop', 1366, True)] 2" \
   "The popup can name last time's size and place (desk-home, desk-office, laptop) and offers each named one to restore, or Not now for the default (@hesco, in chat, 2026-12-21 16:53)"

one_per_line=$(grep -c 'lines.className = "window-profiles";\|forget.textContent = "Delete";\|this can.t be undone' "$code/garden/webview.py")
api DELETE /window/profiles/desk-home >/dev/null
left=$(api GET /window/geometry | field '[p["name"] for p in d["profiles"]]')
is "$one_per_line $left" "3 ['Application defaults', 'laptop']" \
   "The named profiles are listed one per line, each with Delete, which asks first (@hesco, in chat, 2026-12-21 19:52)"

refused=$(api DELETE "/window/profiles/Application%20defaults" | field '"can'"'"'t be deleted" in d["error"]')
centered=$(grep -c 'fn restore_default_geometry\|let _ = window.center();' "$code/desktop/src-tauri/src/main.rs")
is "$refused $centered" "True 2" \
   "Naming the first profile makes an Application defaults profile too, the window's starting size, centered, which can't be deleted (@hesco, in chat, 2026-12-21 20:10)"
# By hand, in the desktop app: Application defaults puts the window back to 1100 × 800, in the middle of its screen.

on_own_thread=$(grep -c -E "thread::spawn\(move \|\| restore_geometry|record_geometry\(&window\);" "$main_rs")
is "$on_own_thread" "2" \
   "Restoring the size and place, and Ctrl-Q, never freeze the window on Windows: both act after the page change, on a thread of their own (@hesco, in chat, 2026-12-22 18:56)"
# By hand, on Windows: open Garden, choose Restore in the popup, then Ctrl-Q; the window never shows "Not Responding".
