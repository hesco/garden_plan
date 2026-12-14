#!/usr/bin/env bash
# Acceptance for #41 (what depends on where you garden; PR #76): the design note "garden location", and every generic crop
# value with a provenance and a source (rule 8). Reads the checkout's files; no garden command needed.
#   prove tests/acceptance/0041_garden_location.t      or   bash tests/acceptance/0041_garden_location.t
# By hand: estimates show orange italic in the workbook and the report (rule 8).
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
page="$code/docs/dev/garden_location.md"     # the design note "garden location" (@hesco, 2026-12-13)

plan 8

ok $([ -f "$page" ]; echo $?) "docs/dev/garden_location.md exists (the design note on what depends on where you garden)"
for field in "Frost and anchor dates" "Latitude" "Cold hardiness" "Whether perennials overwinter" "Market prices"; do
    like "$(cat "$page" 2>/dev/null)" "^\| $field" "it lists: $field"
done
missing=$(python3 - "$code/data/crops/crop_reference.json" <<'PY'
import json, sys
reference = json.load(open(sys.argv[1], encoding="utf-8"))
default = reference.get("provenance_default") or {}
gaps = [name for name, crop in reference["crops"].items()
        if not ((crop.get("provenance") or default).get("provenance") and (crop.get("provenance") or default).get("source"))]
print(len(gaps), " ".join(gaps[:5]))
PY
)
is "$missing" "0 " "every crop in crop_reference.json has a provenance and a source (its own or provenance_default)"

TODO="#41 Q1: a decision on zone profiles for the planting templates"
like "$(cat "$page" 2>/dev/null)" "Decided \([0-9-]+\)" "the decision on zone profiles is recorded"
TODO=
