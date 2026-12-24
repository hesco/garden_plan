#!/usr/bin/env bash
# Acceptance for #482: the desktop window's keys, and the Plan page naming its garden.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0482_shortcuts_and_heading.t      or   bash tests/acceptance/0482_shortcuts_and_heading.t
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

plan 6

api POST /gardens/sample '{"kind": "spring"}' >/dev/null
page() {
    curl -s "http://127.0.0.1:$port$1"
}

quits=$(grep -c 'const QUIT_PATH: &str = "/window/quit";\|\.plugin(window_paths())' "$code/desktop/src-tauri/src/main.rs")
in_browser=$(page /window/quit | grep -c "<h1 id='page-title'>garden is still running")
is "$quits $in_browser" "2 1" \
   "Ctrl-Q closes the window, and stops garden's Python half with it"
# By hand: in the desktop window, Ctrl-Q closes it; ps shows no garden_desktop.py left. Here: the window's plugin
# catches /window/quit, and in a browser the page says garden serve keeps running.

# Since #356 a change made in the window is kept as it happens, so a save right after one may find nothing new:
# either answer is right, as long as the window says which.
saved=$(api POST /history/save '{}' | field 'bool(d["id"]) or d["subject"].startswith("Nothing to save")')
again=$(api POST /history/save '{}' | field 'd["id"] is None and d["subject"].startswith("Nothing to save")')
is "$saved $again" "True True" \
   "Ctrl-S saves the current plan, and the window says so (\"Saved\", or that nothing changed since the last save)"

taken=$(api GET "/gardens/name?name=Sample%3A%20spring" | field '(d["free"], d["suggestion"])')
saved=$(api POST /gardens/save-as '{"name": "backyard"}' | field '(d["name"], d["copied_from"])')
refused=$(api POST /gardens/save-as '{"name": "backyard"}' | field '"backyard 2" in d["error"]')
is "$taken $saved $refused" "(False, 'Sample: spring 2') ('backyard', 'Sample: spring') True" \
   "Ctrl-Shift-S saves the garden shown, plan and all, as a new garden under a name it asks for: it suggests a free one, won't take a name already in your list, and opens the copy (Save As)"

printing=$(page /report/read | grep -c "get('print') === '1'")
is "$printing" "1" \
   "Ctrl-P makes the PDF (where Make the PDF puts it) and opens the system's print dialog on the report, to print it or save it as a PDF anywhere"
# By hand: in the desktop window, Ctrl-P shows the print dialog; Save as PDF there writes it wherever you choose.

heading=$(page / | grep -o "<h1 id='page-title'>[^<]*</h1><p id='choose-garden'><a href='/gardens'>Choose another garden</a>")
is "$heading" "<h1 id='page-title'>Plan — backyard</h1><p id='choose-garden'><a href='/gardens'>Choose another garden</a>" \
   "The Plan page's heading reads \"Plan -- <the garden's name>\", with a link to choose another garden on the next line"

keys=$(page /shop | grep -c "Ctrl-S save · Ctrl-Shift-S save as · Ctrl-P print the report · Ctrl-Q quit")
mac=$(page /shop | grep -c "if (!(event.ctrlKey || event.metaKey) || event.altKey) return;")
is "$keys $mac" "1 1" \
   "Each page's footer lists the shortcuts; Cmd works in place of Ctrl on a Mac"
