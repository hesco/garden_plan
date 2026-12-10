#!/usr/bin/env bash
# Acceptance for #113 (seed apply and data dump in a garden without Settings). Closed; tested as it behaves on master.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/113_no_plan_yet.t      or   bash tests/acceptance/113_no_plan_yet.t
# The unit tests are tests/unit/test_no_plan_yet.py. Found while re-applying the #60 record (PR #75).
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

plan 6

# A garden with only the shared data: the project's data/, without Settings or a plan.
shared="$tmp/shared"
mkdir -p "$shared"
(cd "$code/data" && tar cf - --exclude=./local --exclude=./zones --exclude=__pycache__ .) | (cd "$shared" && tar xf -)
g --data-dir "$shared" data load -y -q >/dev/null
record="$shared/seeds/records/victoryseeds-com-texas-early-grano-502-prr-onion.json"

applied=$(g --data-dir "$shared" seed apply --update "$record"; echo "exit $?")
like "$(printf '%s\n' "$applied" | tail -1)" "^exit 0$" "in a garden without Settings, seed apply exits 0"
like "$applied" "seed costs rows added" "and prints its usual report"
like "$applied" "plan not calculated: Settings has no value" "and says in one line that the plan's calculations were skipped"

rm -f "$shared/seeds/costs.csv"
dumped=$(g --data-dir "$shared" data dump; echo "exit $?")
like "$dumped" "plan not calculated" "data dump in that garden skips the calculated plan files, saying so"
is "$(test -f "$shared/seeds/costs.csv" && printf '%s\n' "$dumped" | tail -1)" "exit 0" "and writes the shared files (seeds, crops)"

unlike "$(g seed apply --update "$record")" "plan not calculated" "in a garden with Settings, seed apply behaves as before"
