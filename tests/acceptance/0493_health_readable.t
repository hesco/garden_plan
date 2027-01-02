#!/usr/bin/env bash
# Acceptance for #493: the Health page readable without color, and a link to the Works on my platform form.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0493_health_readable.t      or   bash tests/acceptance/0493_health_readable.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
command -v curl >/dev/null || { echo "1..0 # SKIP no curl"; exit 0; }

tmp=$(mktemp -d)
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
export BROWSER=true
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
plan 4

api POST /gardens/sample '{"kind": "spring"}' >/dev/null
page=$(curl -s "http://127.0.0.1:$port/doctor")

labels=$(echo "$page" | grep -o "<span class='health-label'>[^<]*</span>" | sort -u | sed "s/<[^>]*>//g" | tr '\n' '|')
fail_rule=$(echo "$page" | grep -c "li.finding-fail { background: #fbd9cc; border-left: 8px solid #a33a00; color: #000; font-weight: 600; }")
case "$labels" in *"✓ ok|"*) ok_label=yes ;; *) ok_label=no ;; esac
is "$ok_label $fail_rule" "yes 1" \
   "Each finding says what it is in words and a symbol, not by color alone: ✓ ok, ⚠ warning, ✗ FAIL; failures and warnings stand out by weight and fill, readable in grey scale"

order=$(echo "$page" | grep -o "<li class='finding-[a-z]*'>" | sed "s/.*finding-\([a-z]*\).*/\1/" | uniq | tr '\n' ' ')
summary=$(echo "$page" | grep -o "<p class='health-summary[^>]*>[^<]*</p>" | wc -l)
case "$order" in "fail warn ok "|"warn ok "|"fail ok "|"ok ") in_order=yes ;; *) in_order="no: $order" ;; esac
is "$in_order $summary" "yes 1" \
   "The page opens with a count (\"1 failure, 2 warnings\"), failures first"

opened=$(api POST /feedback/works-with-report '{}' | field 'd["opened"]')
report=$(python3 -c 'import sys, urllib.parse; print(urllib.parse.parse_qs(urllib.parse.urlsplit(sys.argv[1]).query)["doctor_report"][0].splitlines()[0][:22])' "$opened")
is "${opened%%&*} $report" "https://github.com/hesco/garden_plan/issues/new?template=4_works_on_my_platform.yml garden doctor --report" \
   "A \"Tell us it works (or doesn't)\" link opens the Works on my platform form in the browser, with garden doctor --report's plain text (no color) already in its report field"

cut=$(cd "$code" && python3 -c 'from garden import feedback; a = feedback.works_address("ok    a line\n" * 2000); print(len(a) <= feedback.LONGEST_ADDRESS, "paste%20all%20of%20it" in a)')
is "$cut" "True True" \
   "A report too long for a web address is cut with a note saying how to paste the rest"
