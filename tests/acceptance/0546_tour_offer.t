#!/usr/bin/env bash
# Acceptance for #546: the tour offered on the window's first opening, even with a garden already.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove -v tests/acceptance/0546_tour_offer.t      or   bash tests/acceptance/0546_tour_offer.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
command -v curl >/dev/null || { echo "1..0 # SKIP no curl"; exit 0; }

tmp=$(mktemp -d)
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
mkdir -p "$HOME"

PYTHONPATH="$code" python3 -m garden init backyard --postal 66044 --non-interactive >/dev/null 2>&1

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

plan 3

offered=$(api GET /tour/offer | field 'd["offer"]')
script=$(curl -s "http://127.0.0.1:$port/" | grep -c "async function offerTour()")
is "$offered $script" "True 1" \
   "The first time the desktop window opens, the tour is offered, whether or not a garden already exists (@hesco, in chat, 2026-12-24 11:12; (b) at 11:28: a one-line offer at the top of the page)"
# By eye: the Plan page shows "New here? …" under its title, with Take the tour and No thanks.

declined=$(api POST /tour/offer '{}' | field 'd["offer"]')
later=$(api GET /tour/offer | field 'd["offer"]')
menu=$(curl -s "http://127.0.0.1:$port/" | grep -c 'id="nav-tour"')
is "$declined $later $menu" "False False 1" \
   "Every later opening starts without it; Take the tour in the menu still starts it any time"

first_run=$(cd "$code" && python3 -m unittest tests.unit.test_tour.TourTest 2>&1 | tail -1)
is "$first_run" "OK" \
   "With no garden at all, the tour still starts after the first garden is made, as #459 promised"
