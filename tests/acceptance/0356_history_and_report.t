#!/usr/bin/env bash
# Acceptance for #356: undo and the report, from the window's API.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0356_history_and_report.t      or   bash tests/acceptance/0356_history_and_report.t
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

plan 11

api POST /gardens/sample '{"kind": "spring"}' >/dev/null

first=$(api POST /history '{"note": "before more bags"}' | field 'd["id"][:8]')
planting=$(api GET /plantings | field 'd[0]["planting_id"]')
api PATCH "/plantings/$planting/bags" '{"bags": 4}' >/dev/null
api POST /history '{"note": "four bags"}' >/dev/null
listed=$(api GET /history | field '[e["subject"].split(":")[-1].strip() for e in d[:3]]')
is "$listed" "['four bags', 'bags_to_plant 1 → 4.0', 'before more bags']" \
   "GET /api/v1/history lists the plan's snapshots (#295), newest first"

refused=$(api POST "/history/$first/restore" '{}' | field '"confirm" in d["error"]')
restored=$(api POST "/history/$first/restore" '{"confirm": true}' | field 'd["restored"]["subject"]')
is "$refused $restored" "True before more bags" \
   "POST /api/v1/history saves one with a note; POST /api/v1/history/{id}/restore restores one, with confirm: true"

made=$(api POST /report '{}' | field '(d["pdf"].endswith("_report.pdf") and d["pages"] > 5) if "pdf" in d else ("chromium" in d["error"].lower())')
is "$made" "True" \
   "POST /api/v1/report builds the PDF and returns its path, for the window to open; without Chromium, a 4xx says how to install it"

described=$(api GET /openapi.json | field 'sorted(p for p in ("/api/v1/history", "/api/v1/history/{id}/restore", "/api/v1/report", "/api/v1/report/open") if p in d["paths"])')
is "$described" "['/api/v1/history', '/api/v1/history/{id}/restore', '/api/v1/report', '/api/v1/report/open']" \
   "Each route is in /api/v1/openapi.json, with a test"

freshness=$(api GET /report | field 'sorted(d)')
is "$freshness" "['made', 'pdf', 'stale']" \
   "The Report page says when the last PDF was made, and says so when the plan has changed since: Open never passes off an older report as the plan (@hesco, in chat, 2026-12-21 14:35)"

read_here=$(curl -s "http://127.0.0.1:$port/report/read" | grep -c "<div class='read-here'>")
is "$read_here" "1" \
   "Read it here centers the report in a column of a page's width (@hesco, in chat, 2026-12-21 14:35)"

needs=$(python3 -c 'import json, sys; deb = json.load(open(sys.argv[1]))["bundle"]["linux"]["deb"]; print(sorted(name for name in deb["depends"] if name in ("python3-dulwich", "python3-matplotlib", "python3-pypdf")), [name for name in deb["recommends"] if name == "chromium"])' "$code/desktop/src-tauri/tauri.conf.json")
is "$needs" "['python3-dulwich', 'python3-matplotlib', 'python3-pypdf'] ['chromium']" \
   "The desktop .deb brings what History and the PDF need (python3-dulwich, python3-matplotlib, python3-pypdf) and recommends chromium, which prints the PDF without Playwright (@hesco, in chat, 2026-12-21 14:35)"

answered=$(grep -c -E "makeReport\(this\)|working\(button, \"Making the PDF…\"\)|Handing it to your PDF viewer…|It's open in your PDF viewer\." "$code/garden/webview.py")
is "$answered" "4" \
   "Make the PDF answers the click at once: the button reads Making the PDF… with the seconds counting, then the page says it's handing the PDF to your viewer, then that it's open (@hesco, in chat, 2026-12-22 21:13)"
# By hand: Reports → Report → Make the PDF; the button counts up, greyed out, until the PDF viewer opens.

asks_on_page=$(cd "$code" && python3 -m unittest tests.unit.test_report_window.ReportInTheWindowTest.test_restore_asks_on_the_page_and_both_buttons_show_they_are_working 2>&1 | tail -1)
is "$asks_on_page" "OK" \
   "Restore asks on the page, not in a browser dialog the desktop window may not show, and both History buttons say they're working until done (@hesco, in chat, 2026-12-24 06:31)"
# By eye: History, Restore on a row: the row asks "Restore the plan to …? … Yes, restore / Cancel"; Yes reads "Restoring… Ns" until the page reloads.


changed_in_window=$(cd "$code" && python3 -m unittest tests.unit.test_report_window.ReportInTheWindowTest.test_a_change_made_in_the_window_is_a_snapshot_history_lists_and_restore_undoes 2>&1 | tail -1)
is "$changed_in_window" "OK" \
   "A change made in the window (Find a crop, Set bags) is kept in the history as a command's is, so History lists it and Restore undoes it: \"returning to the history page, I saw no new revision\" (@hesco, in chat, 2026-12-24 06:50)"

noted=$(cd "$code" && python3 -m unittest tests.unit.test_report_window.ReportInTheWindowTest.test_a_note_keeps_a_snapshot_even_when_nothing_changed tests.unit.test_report_window.ReportInTheWindowTest.test_restoring_the_plan_as_it_is_says_so_where_it_can_be_seen 2>&1 | tail -1)
is "$noted" "OK" \
   "Keep a snapshot now with a note always keeps one, and Restore says what came of it where it can be seen: \"saw no reload. saw no message.\" (@hesco, in chat, 2026-12-24 06:50)"
# By eye: Find a crop, set bags on a crop; History shows a new top row naming the change; Restore on the row below it brings the bags back.
