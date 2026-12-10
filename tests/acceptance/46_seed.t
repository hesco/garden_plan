#!/usr/bin/env bash
# Acceptance for #46 (garden seed). Closed; its acceptance derived from what was built (see the ticket's comment). Offline: saved pages only.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/46_seed.t      or   bash tests/acceptance/46_seed.t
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

examples="$code/seed_ingest_example"
page="$examples/rareseeds-com-mizuna-early.html"
url=https://www.rareseeds.com/products/mizuna-early

plan 6

like "$(g seed fetch --html "$page" --url "$url" --no-images)" "data/local/seed_ingest/rareseeds-com-mizuna-early\.json" \
     "seed fetch parses a page into a record"
applied=$(g seed apply data/local/seed_ingest/rareseeds-com-mizuna-early.json -y)
like "$applied" "seed costs rows added: [0-9]+" "seed apply writes it to the database, with a report of what changed"
is "$(g data sql "SELECT count(*) FROM seed_costs WHERE packet_label LIKE '%200 seeds%' AND vendor LIKE 'Baker Creek%'" | tail -1 | grep -c '^[1-9]')" 1 \
   "(seed_costs, with its vendor)"
like "$(g seed rename "Mizuna 'Early'" "Mizuna 'Early Green'" -y)" "Early Green" "seed rename renames a variety everywhere"
like "$(g seed fill --variety "Mizuna 'Early Green'" -y)" "^Mizuna 'Early Green': [0-9]+ blank\(s\) filled from varieties row: " "seed fill fills blanks from the crop's profile"
like "$("$python" "$code/scripts/seed_ingest.py" apply x.json 2>&1)" "garden seed apply" "scripts/seed_ingest.py points to garden seed for apply"
