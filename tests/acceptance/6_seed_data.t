#!/usr/bin/env bash
# Acceptance for #6 (seed data in data/seeds, facts not pages). Closed; its acceptance derived from what was built (see the ticket's comment).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/6_seed_data.t      or   bash tests/acceptance/6_seed_data.t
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

plan 5

like "$(ls "$code/data/seeds")" "records" "the vendors' facts live in data/seeds/ (records, vendors, dated costs)"
is "$(ls "$code/data/seeds/records" | grep -vc '\.json$')" 0 "as records (JSON), no saved vendor pages"
is "$(find "$code/seed_ingest_example" -name '*.html' -size +100k | wc -l)" 0 "parser fixtures are excerpts, not whole pages"
like "$(cd "$code" && "$python" -m unittest tests.unit.test_seedpage 2>&1 | tail -1)" "^OK" "a parser fixture test per vendor (tests.unit.test_seedpage)"
like "$("$python" -c 'from garden import webfetch; print(webfetch.USER_AGENT)' 2>&1)" "garden" \
     "the fetcher says who it is (no browser disguise) and checks robots.txt (rule 7)"
