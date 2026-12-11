#!/usr/bin/env bash
# Acceptance for #25 (a GUI on the garden API), the spike (PR #95): `garden serve`, a read-only web view on this
# computer. Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway
# HOME; never your own garden. The server runs on a spare port and is stopped at the end.
#   prove tests/acceptance/25_serve.t      or   bash tests/acceptance/25_serve.t
# The server runs with LibreOffice and python3-uno hidden (a stand-in `uno` that won't import, a PATH without soffice)
# and needs no Chromium. By hand: it runs on Windows and macOS with the standard library only; and the pages, by eye.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
command -v curl >/dev/null || { echo "1..0 # SKIP needs curl"; exit 0; }
GARDEN=$(command -v "$GARDEN")
fixture="$here/../fixtures/garden_plan_2027.ods"
python=$(dirname "$GARDEN")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3

tmp=$(mktemp -d)
server=""
trap '[ -n "$server" ] && kill "$server" 2>/dev/null; rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

mkdir -p "$tmp/no-uno" "$tmp/no-lo-bin"
printf 'raise ImportError("uno hidden by the acceptance test")\n' > "$tmp/no-uno/uno.py"
for tool in sh git env dirname basename uname; do
    found=$(command -v "$tool") && ln -s "$found" "$tmp/no-lo-bin/$tool"
done

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
code=$(g config paths | sed -n 's/^ *program (code) *//p')

port=$("$python" -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
base="http://127.0.0.1:$port"
PYTHONPATH="$tmp/no-uno${PYTHONPATH:+:$PYTHONPATH}" PATH="$tmp/no-lo-bin" "$GARDEN" serve --port "$port" >"$tmp/serve.log" 2>&1 &
server=$!
for attempt in $(seq 1 50); do
    curl -s -o /dev/null "$base/" && break
    sleep 0.2
done

plan 10

like "$(cat "$tmp/serve.log")" "^Your garden at $base/ +\(" "garden serve starts, with no LibreOffice or python3-uno"

steps=$(g plant list --enabled --dates | tail -n +2 | wc -l)
plan_page=$(curl -s "$base/")
is "$(printf '%s' "$plan_page" | grep -oE '<tr[^>]*><td>' | wc -l)" "$steps" \
   "the Plan page shows the same planting steps as garden plant list --enabled --dates"
like "$plan_page" "<td>Beets \(variety TBD\) — seed</td><td>direct sow</td><td[^>]*>2</td><td>2026-11-28</td>" \
     "with the same dates and bags"

shop_total=$(g shop | sed -n 's/.*Total with a researched price: //p')
like "$(curl -s "$base/shop")" "$(printf '%s' "$shop_total" | sed 's/[$.]/\\&/g')" "the Shopping list shows garden shop's total ($shop_total)"

doctor_quick=$(g doctor --quick)
like "$doctor_quick" "^WARN  text dump differs from the database in [0-9]+ file" "(garden doctor --quick finds the text dump behind)"
like "$(curl -s "$base/doctor")" "<li class='warn'>text dump differs from the database in [0-9]+ file" \
     "and the Health page shows that finding too"

# Since #101 (PR #105), changes go through /api/v1 and a POST to a page is 405, not 501; the pages stay read-only.
is "$(curl -s -o /dev/null -w '%{http_code}' -X POST "$base/")" 405 "the pages refuse POST (405: changes go through the JSON API)"

other_address=$(hostname -I 2>/dev/null | awk '{print $1}')
if [ -z "$other_address" ]; then
    skip "no address but 127.0.0.1 here to try"
else
    refused=$("$python" -c 'import socket, sys; s = socket.socket(); s.settimeout(2); print(s.connect_ex((sys.argv[1], int(sys.argv[2]))) != 0)' "$other_address" "$port")
    is "$refused" True "and answers on 127.0.0.1 only (refused on $other_address)"
fi

like "$(cd "$code" && "$python" -m unittest tests.unit.test_serve 2>&1 | tail -1)" "^OK" "tests.unit.test_serve"

TODO="#101, #102 (PRs #105, #115): the edit pages"
is "$(curl -s -o /dev/null -w '%{http_code}' "$base/api/v1/plantings")" 200 \
   "next: changes through the JSON API, seen by garden plant list"
