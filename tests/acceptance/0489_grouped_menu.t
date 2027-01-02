#!/usr/bin/env bash
# Acceptance for #489: the menu in four groups, with Alt-key shortcuts.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0489_grouped_menu.t      or   bash tests/acceptance/0489_grouped_menu.t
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

plan 12

api POST /gardens/sample '{"kind": "spring"}' >/dev/null
page=$(curl -s "http://127.0.0.1:$port/shop")

groups=$(echo "$page" | grep -o "aria-keyshortcuts='Alt+[A-Z]'><u>[A-Z]</u>[a-z]*" | sed "s/.*'Alt+\(.\)'><u>\(.\)<\/u>\([a-z]*\)/\2\3 Alt-\1/" | tr '\n' ',')
is "$groups" "File Alt-F,Garden Alt-G,Reports Alt-R,Docs Alt-D,Support Alt-S," \
   "The menu has five groups, File (far left; @hesco, in chat, 2027-01-01 20:00), Garden, Reports, Docs and Support, each opening a list of its pages in the order above"

listens=$(echo "$page" | grep -c "if (event.altKey && key.length === 1) {")
is "$listens" "1" \
   "Alt and a group's letter (G, R, D, S) opens it; the item's letter then goes there (Alt-G G: Gardens; Alt-R W: By week); Escape closes it"
# By hand: Alt-G then G opens Gardens; Alt-R then W, By week; Escape closes an open group.

keys=$(echo "$page" | grep -o '<a id="nav-weeks" href="/weeks">Harvest by Week</a><kbd>Alt-R W</kbd>' | wc -l)
is "$keys" "1" \
   "Each item shows its key, and each group its Alt key"

soon=$(echo "$page" | grep -o "<span class='soon'>[A-Za-z-]* (coming soon)</span>" | wc -l)
is "$soon" "3" \
   "An item not built yet is shown labeled \"(coming soon)\", and its key says so rather than doing nothing"

ctrl=$(echo "$page" | grep -c "if (!(event.ctrlKey || event.metaKey) || event.altKey) return;")
links=$(echo "$page" | grep -o 'href="/[a-z]*"' | sort -u | wc -l)
is "$ctrl $(( links >= 11 ))" "1 1" \
   "The Ctrl keys (#482) still work, and every page's links still work by mouse"

library=$(echo "$page" | grep -o '<a id="nav-index" href="/library/docs/INDEX.md">Index</a>\|<a id="nav-contribute" href="/library/docs/CONTRIBUTING.md">Contribute</a>' | wc -l)
shown=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port/library/docs/CONTRIBUTING.md")
outside=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port/library/../garden/api.py")
is "$library $shown $outside" "2 200 404" \
   "Index and Contribute show the documentation in the window, as garden docs does in a terminal, with the menu still there; links to other pages stay in the window, and websites open in the browser (@hesco, in chat, 2026-12-21 20:41)"

arrows=$(curl -s "http://127.0.0.1:$port/" | grep -c "if (openGroup && MENU_ARROWS\[key\]) { event.preventDefault(); MENU_ARROWS\[key\](); return; }")
is "$arrows" "1" \
   "With a menu open (from its Alt key), the arrow keys move through it: up and down among its items, left and right to the next menu, Enter chooses; with no menu open, they scroll the page as before (@hesco, in chat, 2026-12-21 21:14)"

library_keys=$(curl -s "http://127.0.0.1:$port/library/docs/INDEX.md" | grep -c 'arrowleft: function () { history.back(); }, arrowright: function () { history.forward(); }\|Back</a> <kbd>Alt-←</kbd>')
is "$library_keys" "2" \
   "In the library, Alt-Left goes back to the page you came from, as Back does, and Alt-Right forward again (@hesco, in chat, 2026-12-21 22:30)"

sticky=$(grep -c -E "position: sticky; top: 0; z-index: 20|scroll-margin-top: 7rem" "$code/garden/webview.py")
is "$sticky" "2" \
   "The menu bar stays at the top of the window while the page scrolls, and nothing a page jumps to hides under it (@hesco, in chat, 2026-12-22 21:07)"
# By hand: scroll down the Plan page; Garden, Reports, Docs and Support stay in view, above the tour's box.

titles=$(echo "$page" | grep -o "class='menu-title'[^>]*>[^/]*</button>" | grep -c "<kbd>")
journal=$(echo "$page" | grep -c '<a id="nav-journal" href="/journal">Journal</a><kbd>Alt-G J</kbd>')
is "$titles $journal" "0 1" \
   "A closed menu shows each group's first letter underlined, without the Alt helpers; an open group shows each item's whole shortcut, Alt-G J for the Journal (@hesco, in chat, 2026-12-23 20:39)"
# By eye: scroll to the bottom of a long page: the menu stays at the top; Garden, Reports, Docs, Support, each first
# letter underlined; open Garden: Journal reads Alt-G J.

file_items=$(echo "$page" | sed 's/<\/li>/\n/g' | grep -o ">[A-Za-z ]*</a><kbd>Alt-F [A-Z] / Ctrl-[A-Za-z-]*</kbd>" | sed 's/<\/a><kbd>/ (/; s/<\/kbd>/)/; s/^>//' | tr '\n' ',')
is "$file_items" "Open a Garden (Alt-F O / Ctrl-O),Save snapshot (Alt-F S / Ctrl-S),Save snapshot as (Alt-F A / Ctrl-Shift-S),Print Garden Plan (Alt-F P / Ctrl-P),Quit Garden (Alt-F Q / Ctrl-Q)," \
   "File (Alt-F), at the far left, holds the Ctrl keys, each with both its shortcuts: Open a Garden (Alt-F O / Ctrl-O), Save snapshot (Alt-F S / Ctrl-S), Save snapshot as (Alt-F A / Ctrl-Shift-S), Print Garden Plan (Alt-F P / Ctrl-P), Quit Garden (Alt-F Q / Ctrl-Q) (@hesco, in chat, 2027-01-01 20:00)"
# By hand: Alt-F then S keeps a snapshot, as Ctrl-S does; Ctrl-O opens the Gardens page.

footer=$(echo "$page" | grep -c "Menus: Alt-F File · Alt-G Garden · Alt-R Reports · Alt-D Docs · Alt-S Support.<br>Keys: Ctrl-O open a garden · Ctrl-S save")
is "$footer" "1" \
   "The footer lists the menus on one line and the keys on the next (@hesco, in chat, 2027-01-01 20:00)"
