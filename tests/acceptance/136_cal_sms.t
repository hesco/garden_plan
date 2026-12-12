#!/usr/bin/env bash
# Acceptance for #136 (garden cal sms). Not built yet (low priority; the provider is #136 Q1). Only --dry-run runs.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/136_cal_sms.t      or   bash tests/acceptance/136_cal_sms.t
# By hand: sending through the provider chosen in Q1, configured once, with no credentials in the repository.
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

plan 2
TODO="#136: garden cal sms (waiting on Q1, the provider)"

dry_run=$(g cal sms --dry-run --date 2027-03-08)
is "$(printf '%s' "$dry_run" | wc -c | awk '{print ($1 > 0 && $1 <= 160)}')" 1 \
   "garden cal sms --dry-run prints the text: the weekly title, shortened to one message, with a pointer to the full list"
like "$(g cal sms --dry-run --date 2026-12-28)" "no tasks" "nothing is sent in a week with no tasks"
