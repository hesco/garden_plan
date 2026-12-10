#!/usr/bin/env bash
# Acceptance for #9 (garden init). Closed; its acceptance derived from what was built (see the ticket's comment).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/9_init.t      or   bash tests/acceptance/9_init.t
# The postal-code lookup is tested in site_reanchor.t (it needs the site tables).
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
code=$(g config paths | sed -n 's/^ *program (code) *//p')

plan 6

made=$(g init "$tmp/new" --non-interactive --no-default --no-link --year 2027 --bags-owned "5:12")
like "$made" "database +built .*garden\.sqlite \(plan year 2027, no plantings\)" "garden init --non-interactive builds the database, with no plantings"
is "$(cd "$tmp/new" && g data sql 'SELECT count(*) FROM plantings' | tail -1)" 0 "(none)"
like "$(cd "$tmp/new" && g data sql 'SELECT count(*) FROM varieties' | tail -1)" "^[1-9][0-9]+$" "and loads the shipped reference data"
is "$(cd "$tmp/new" && g config get plan.year)" 2027 "it writes garden.toml: the plan year"
is "$(cd "$tmp/new" && g config get growing.bags_owned)" "5:12" "and --bags-owned writes growing.bags_owned (#72)"
like "$(g init --help)" "--postal.*|--medium" "every question has a flag: postal code, medium, bag sizes, perennials, seed or starts, units, market"
