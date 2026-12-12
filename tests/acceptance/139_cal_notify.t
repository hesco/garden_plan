#!/usr/bin/env bash
# Acceptance for #139 (garden cal notify). Not built yet. Everything past --dry-run needs the hosted service (#103): those lines skip.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/139_cal_notify.t      or   bash tests/acceptance/139_cal_notify.t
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
TODO="#139: garden cal notify (waiting on its Questions on Design)"

dry_run=$(g cal notify --dry-run)
like "$dry_run" "^\{" "garden cal notify --dry-run prints the notification plan as JSON, and sends nothing, without an account"
like "$dry_run" '"weekly"' "the weekly messages read the same as #85's weekly calendar events"
TODO=""
skip "the POST, the sending job, SMS-to-email, the monthly nudge and the error cases need the hosted service (#103, tests/serverspec/)"
