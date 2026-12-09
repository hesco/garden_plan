#!/usr/bin/env bash
# Acceptance for #135 (garden cal email). Not built yet: TODO. Nothing is ever sent from a test: only --dry-run runs.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/135_cal_email.t      or   bash tests/acceptance/135_cal_email.t
# By hand: sending through the machine's own mail system (rule 6), once you have one set up.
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

plan 5
TODO="#135: garden cal email"

dry_run=$(g cal email --dry-run --date 2027-03-08)
like "$dry_run" "^Subject: " "garden cal email --dry-run prints the message for the coming week (subject = the weekly event's title), with nothing sent"
like "$(g cal email --dry-run --date 2026-12-28)" "no tasks" "it sends nothing in a week with no tasks, and says so"
like "$(g cal email --dry-run --date 2027-06-07 --harvest-only)" "[Hh]arvest" "--with-harvest / --harvest-only as in garden cal"
like "$(g cal email --help)" "cron|systemd" "the weekly send is a scheduled job the user sets up once, documented"
TODO=""
is "$(grep -ci 'password' garden.toml)" 0 "no password in garden.toml"
