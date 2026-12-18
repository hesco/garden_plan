#!/usr/bin/env bash
# Acceptance for #229: short codes for varieties and plantings: `s` for what garden ships, `u` for what you add,
# each given once and never reused; `garden find TEXT` shows them; every command that wants a variety or a planting
# takes one. One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0229_short_codes.t      or   bash tests/acceptance/0229_short_codes.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" XDG_DOCUMENTS_DIR="$tmp/Documents"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN
garden_dir="$tmp/Documents/garden_plans/plot"
g() { (cd "$garden_dir" && "$GARDEN" "$@" 2>&1 </dev/null); }
(cd "$tmp" && "$GARDEN" init plot --non-interactive --no-link >/dev/null 2>&1)

plan 13

henry=$(g find "Good King Henry (variety TBD)" --varieties --json | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["code"])')
like "$(g plant templates | grep "Good King Henry (variety TBD)")" "^$henry +Good King Henry \(variety TBD\) " \
     "garden plant templates (and plant list) show each variety's code in the first column (plant list: each planting's, in its last)"

g plant enable "$henry" --bags 2 --yes >/dev/null
like "$(g plant list --enabled | sed 1d | cut -d, -f1) | $(diff <(g plant templates "$henry" | sed 1d) <(g plant templates "Good King Henry (variety TBD)") && echo same)" \
     "^Good King Henry \(variety TBD\) — seed \| same$" \
     "every command that takes a VARIETY accepts its code in place of the name (and the full name still works)"

like "$(g find king good --varieties | tr '\n' ' ')" "^Varieties: +s[0-9]{4} +Good King Henry +$henry +Good King Henry \(variety TBD\)" \
     "(and garden find takes any words of a name, unquoted, in any order: garden find king good, #238)"

like "$(g crops list | grep "Good King Henry (variety TBD)")" "^$henry +Good King Henry \(variety TBD\) " \
     "(and garden crops list shows each variety's code in the first column, #238)"
like "$(g crops show "$henry" | sed -n 2p) | $(g crops set "$henry" days_to_harvest 61 --source "my notes" -y | sed -n 2p)" \
     "^s[0-9]{4}  Good King Henry \(variety TBD\) .*\| Set Good King Henry \(variety TBD\) days_to_harvest: .* -> 61 \(provenance user\)" \
     "(and garden crops show, set and alias take a code, #238)"

planting=$(g plant list --enabled | tail -1 | awk -F, '{print $NF}')
like "$( (g plant status "$planting" --set direct-sown --date 2027-03-01; g log harvest 1 lb --planting "$planting") | tr '\n' ' ')" \
     "is gkh\|LSF27\|-28\|direct.*status new -> direct-sown, planted 2027-03-01.*logged harvest, .*gkh\|LSF27\|-28\|direct; 1 lb" \
     "plantings get codes too: garden plant status CODE, garden log harvest --planting CODE"

sql() { python3 -c 'import sqlite3, sys; c = sqlite3.connect(sys.argv[1]); c.execute(sys.argv[2]); c.commit()' \
            "$garden_dir/data/local/garden.sqlite" "$1"; }
sql "INSERT INTO varieties (ord, variety) VALUES (9999, 'Kale ''Lacinato''')"      # a variety of your own
like "$henry $(g find lacinato --varieties | tr '\n' ' ')" "^s[0-9]+ .*u[0-9]+ +Kale 'Lacinato'" \
     "codes come in two spaces of 1-9999: s for what garden ships (the same in every garden), u for what you add"

before=$(g data codes)
g save --no-commit >/dev/null
rm "$garden_dir/data/local/garden.sqlite"
g data load >/dev/null
sql "INSERT INTO varieties (ord, variety) VALUES (10000, 'Aaa first by name')"
sql "DELETE FROM varieties WHERE variety = 'Kale ''Lacinato'''"
g data codes --assign >/dev/null
after=$(g data codes)
lacinato=$(printf '%s\n' "$before" | grep "Kale 'Lacinato'" | awk '{print $1}')
like "$(diff <(printf '%s\n' "$before") <(printf '%s\n' "$after") | grep '^[<>]' | tr '\n' ' ') | $(printf '%s\n' "$after" | grep -c "^$lacinato ")" \
     "^> u[0-9]+ +variety +Aaa first by name +\| 1$" \
     "a code stays the same for the same variety: across runs, after others are added or removed, after save and data load; never reused"

like "$(g plant enable s9999)" "no variety has the code s9999\. .garden find TEXT. shows codes by name" \
     "a code that matches no variety says so, and how to find one by name; a name still works everywhere a code does"

like "$(g find hen | tr '\n' ' ' | tr -s ' ')" "Varieties: s[0-9]+ Good King Henry s[0-9]+ Good King Henry \(variety TBD\) .*Plantings: s[0-9]+ gkh\|" \
     "a query tool: three characters (hen) give the varieties and plantings that match, each with its code"
like "$(g find hen --json | python3 -c 'import json,sys; m=json.load(sys.stdin); print(len(m), sorted(m[0]))')" \
     "^[0-9]+ \['bags', 'code', 'in_plan', 'kind', 'name'\]" \
     "(--json gives the same list to a program: a GUI's autocomplete or pull-down, #25)"

like "$(g log list --type harvest --json | python3 -c 'import json,sys; e=json.load(sys.stdin)[0]; print(e["planting"], e["planting_code"])')" \
     "^gkh\|LSF27\|-28\|direct $planting$" \
     "a log entry keeps the code of the variety and planting it names, beside the name (what a foreign key will hang on)"

g save --no-commit >/dev/null
codes_before=$(g data codes | md5sum)
g -y data migrate --to 4 >/dev/null
g data migrate >/dev/null
is "$(g data codes | md5sum)" "$codes_before" \
   "v5 reverts (garden data migrate --to 4: the code tables and the log's code columns) and migrates back with the same codes, from the garden's text"
