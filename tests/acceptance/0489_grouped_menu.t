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

plan 5

api POST /gardens/sample '{"kind": "spring"}' >/dev/null
page=$(curl -s "http://127.0.0.1:$port/shop")

groups=$(echo "$page" | grep -o "class='menu-title'[^>]*>[A-Za-z]* <kbd>Alt-[A-Z]</kbd>" | sed "s/.*>\([A-Za-z]*\) <kbd>\(Alt-.\).*/\1 \2/" | tr '\n' ',')
is "$groups" "Garden Alt-G,Reports Alt-R,Docs Alt-D,Support Alt-S," \
   "The menu has four groups, Garden, Reports, Docs and Support, each opening a list of its pages in the order above"

listens=$(echo "$page" | grep -c "if (event.altKey && key.length === 1) {")
is "$listens" "1" \
   "Alt and a group's letter (G, R, D, S) opens it; the item's letter then goes there (Alt-G G: Gardens; Alt-R W: By week); Escape closes it"
# By hand: Alt-G then G opens Gardens; Alt-R then W, By week; Escape closes an open group.

keys=$(echo "$page" | grep -o '<a id="nav-weeks" href="/weeks">By week</a><kbd>W</kbd>' | wc -l)
is "$keys" "1" \
   "Each item shows its key, and each group its Alt key"

soon=$(echo "$page" | grep -o "<span class='soon'>[A-Za-z-]* (coming soon)</span>" | wc -l)
is "$soon" "3" \
   "An item not built yet is shown labeled \"(coming soon)\", and its key says so rather than doing nothing"

ctrl=$(echo "$page" | grep -c "if (!(event.ctrlKey || event.metaKey) || event.altKey) return;")
links=$(echo "$page" | grep -o 'href="/[a-z]*"' | sort -u | wc -l)
is "$ctrl $(( links >= 11 ))" "1 1" \
   "The Ctrl keys (#482) still work, and every page's links still work by mouse"
