#!/usr/bin/env bash
# Acceptance for #28 (`garden crops`: every value of a variety with its provenance; set and alias; PR #76).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0028_crops.t      or   bash tests/acceptance/0028_crops.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
kale="Kale 'Dwarf Siberian'"

plan 16

like "$(g crops list | head -1)" "^code +variety +on +researched +estimated +user +unsourced" "crops list counts each variety's values by provenance"
show=$(g crops show "$kale")
like "$show" "^ +days_to_harvest +[0-9]+ +(researched|estimated)" "crops show lists every value with its provenance"
like "$(g crops show "$kale" -v)" "^ +source: https://www\\.rareseeds\\.com/" "and, with -v, its source"

g crops set "$kale" days_to_harvest 50 --source "my notes" -y >/dev/null
like "$(g crops show "$kale" | grep 'days_to_harvest')" "^ +days_to_harvest +50 +user" "crops set records provenance 'user'"
out=$(g crops set kale days_to_harvest 50 --source x -y); status=$?
is "$(printf '%s\n' "$out" | sed -n '1,2p' | sed -E 's/s[0-9]{4}/sNNNN/')" \
   "garden: no variety named exactly 'kale'; give the name or the code of the one you mean:
  sNNNN $kale" "a prefix matching several varieties is refused, naming them, one a line"
is "$status" 1 "with exit 1"

# A variety added later whose name starts with the alias borrows the aliased crop's planting templates.
python3 - <<'PY'
import csv
path = "data/crops/varieties.csv"
rows = list(csv.reader(open(path, encoding="utf-8")))
kale = next(row for row in rows[1:] if row[1] == "Kale (variety TBD)")
new = list(kale)
new[0] = str(max(int(row[0]) for row in rows[1:] if row[0].isdigit()) + 1)
new[1] = "Lacinato 'Nero di Toscana'"
with open(path, "a", newline="", encoding="utf-8") as varieties:
    csv.writer(varieties, lineterminator="\n").writerow(new)
PY
g data load -y >/dev/null
like "$(g plant templates "Lacinato 'Nero di Toscana'")" "estimated windows \(no planting templates" "before the alias, 'Lacinato …' has no templates (its windows are estimated, #292)"
like "$(g crops alias "Kale (variety TBD)" lacinato -y)" "'lacinato' now finds Kale \(variety TBD\)" "crops alias adds a second name"
like "$(g plant enable "Lacinato 'Nero di Toscana'" --bags 1 -y)" "using the templates of 'Kale \(variety TBD\)' \(alias 'lacinato'\)" \
     "plant enable accepts a variety named by the alias"
# @hesco, reviewing #238 (2026-12-13): "please un-anchor that search ... a case insensitive search", and the words unquoted.
like "$(g crops show siberian DWARF | head -1) | $(g crops show "kale 'dwarf" | head -1)" \
     "^s[0-9]{4}  $kale  \(.*\| s[0-9]{4}  $kale  \(" \
     "crops show finds a variety by any words of its name, in any order and any case"
like "$(g crops show king good tbd | head -1)" "^s[0-9]{4}  Good King Henry \(variety TBD\)  \(" \
     "the words need no quotes"
# @hesco, reviewing #238 (2026-12-13): the code shown; fields asked for by name; the matches one a line, code first.
is "$(g crops show henry | sed -E 's/s[0-9]{4}/sNNNN/')" \
   "garden: 'henry' matches 2 varieties; give the code of the one you mean:
  sNNNN Good King Henry
  sNNNN Good King Henry (variety TBD)" \
   "several matches are listed one a line, each starting with its code"
like "$(g crops show "$kale" | head -1)" "^s[0-9]{4}  $kale  \(" "crops show starts with the variety's four-digit code"
is "$(g crops show "$kale" days_to_harvest spacing_in | sed 1d | awk '{print $1}' | tr '\n' ' ')" "days_to_harvest spacing_in " \
   "crops show CROP FIELD ... shows only the fields named"
like "$(g crops show kale dwarf days_to_harvst)" "no field 'days_to_harvst' on Varieties \(fields: .*days_to_harvest" \
     "a misspelled field gets the list of fields there are"
like "$(g crops list --unresearched days_to_harvest | head -1) | $(g crops list --blank harvest_type | tail -1)" \
     "^code +variety +days_to_harv +provenance \| " \
     "crops list --unresearched FIELD is the research to-do list (blank or estimated); --blank FIELD only the empty values"
# Unit tests: tests/unit/test_crops.py
