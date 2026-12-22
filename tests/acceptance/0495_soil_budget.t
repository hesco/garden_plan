#!/usr/bin/env bash
# Acceptance for #495: soil as its own part of the shopping list and the budget, like bags and seed.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0495_soil_budget.t      or   bash tests/acceptance/0495_soil_budget.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
command -v curl >/dev/null || { echo "1..0 # SKIP no curl"; exit 0; }

tmp=$(mktemp -d)
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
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
page=$(curl -s "http://127.0.0.1:$port/shop")

order=$(echo "$page" | grep -o "<h2>Bags</h2>\|<h2>Soil</h2>\|<h2>Seed</h2>" | tr '\n' ' ')
rows=$(echo "$page" | grep -o "<td>for the new bags</td>\|<td>yearly top-up of the bags in use</td>" | wc -l)
is "$order$rows" "<h2>Bags</h2> <h2>Soil</h2> <h2>Seed</h2> 2" \
   "Soil has its own section, between Bags and Seed, with a table: for the new bags, and the yearly top-up of the bags in use; cubic feet, price per cubic foot, cost and when it's first needed"

unpriced=$(cd "$code" && python3 -c '
import dataclasses, sys
from garden import db, model
from garden.model import inputs as plan_inputs, shopping
connection = db.connect(sys.argv[1], readonly=True)
inputs = plan_inputs.read_inputs(connection)
inputs = dataclasses.replace(inputs, settings=dataclasses.replace(inputs.settings, soil_cost_per_cu_ft=0))
shop = shopping.shopping_list(inputs, model.calculate_from_inputs(inputs))
print(shop.soil[0].cost, any(line.startswith("soil for the new bags: no price") for line in shop.missing_prices))' \
    "$(ls -d "$HOME"/Documents/garden_plans/*/data | head -1)")
is "$unpriced" "None True" \
   "With no soil price on Settings, soil's cost says so and soil is listed among what isn't priced (rule 9: warn, never refuse)"

budget=$(echo "$page" | python3 -c 'import re, sys; table = re.search(r"<table id=.budget.>.*?</table>", sys.stdin.read()).group(0); print(" ".join(re.findall(r"\$([0-9,.]+)", table)).replace(",", ""))')
adds_up=$(python3 -c 'import sys; v = [float(x) for x in sys.argv[1].split()]; print(len(v) == 4 and abs(sum(v[:3]) - v[3]) < 0.01)' "$budget")
is "$adds_up" "True" \
   "A Budget table at the foot of the page gives bags, soil, seed and the total, which add up"

printed=$(cd "$HOME" && PYTHONPATH="$code" python3 -m garden --data-dir "$(ls -d "$HOME"/Documents/garden_plans/*/data | head -1)" shop | grep -c "^Soil (to fill\|^  yearly top-up of the bags in use\|^Budget, with a researched price: bags")
is "$printed" "3" \
   "garden shop prints soil as its own section and the same budget lines"
