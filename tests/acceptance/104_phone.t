#!/usr/bin/env bash
# Acceptance for #104 (garden from the phone). Not built yet: every line is TODO.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/104_phone.t      or   bash tests/acceptance/104_phone.t
# By hand: photos taken against a planting; a native app later, on the same API.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
fixture="$here/../fixtures/garden_plan_2027.ods"
python=$(dirname "$GARDEN")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
code=$(g config paths | sed -n 's/^ *program (code) *//p')

plan 3
TODO="#104: an installable web app (after #101, #102)"

port=$("$python" -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
"$GARDEN" serve --port "$port" >"$tmp/serve.log" 2>&1 &
server=$!
trap 'kill "$server" 2>/dev/null; rm -rf "$tmp"' EXIT
for attempt in $(seq 1 50); do curl -s -o /dev/null "http://127.0.0.1:$port/" && break; sleep 0.2; done
is "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port/manifest.webmanifest")" 200 \
   "an installable web app: phone-sized pages for this week, one-tap status, harvest notes"
like "$(curl -s "http://127.0.0.1:$port/")" "serviceWorker" "offline in the field: changes queue on the phone, conflicts shown"
like "$(ls "$code"/docs/ 2>/dev/null)" "phone|remote" "reaching your own garden: the hosted site or a private network, documented"
