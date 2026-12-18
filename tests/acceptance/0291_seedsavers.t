#!/usr/bin/env bash
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" XDG_DOCUMENTS_DIR="$tmp/Documents"
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
g() { (cd "$tmp" && "$GARDEN" "$@" 2>&1 </dev/null); }

plan 7

g init ss --non-interactive --no-link >/dev/null
data="$tmp/Documents/garden_plans/ss/data"
fixture="$code/seed_ingest_example/shop-seedsavers-org-amish-organic-melon"

is "$([ -s "$fixture.html" ] && [ -s "$fixture.json" ] && echo both)" "both" \
   "A parser fixture for shop.seedsavers.org in seed_ingest_example/ (the Amish melon page) and the record it must give"

g --data-dir "$data" seed fetch --html "$fixture.html" --url https://shop.seedsavers.org/amish-organic-melon \
    --no-images --out "$tmp/records" >/dev/null
record="$tmp/records/shop-seedsavers-org-amish-organic-melon.json"
fact() { python3 -c "import json, sys; facts = json.load(open(sys.argv[1]))['facts']; print(facts.get(sys.argv[2], {}).get('num'))" "$record" "$1"; }

is "$(fact days_to_maturity)" "85" "From that page: days to maturity 80-90 (85)"
is "$(fact planting_depth_in) $(fact spacing_in)" "0.5 72" "... planting depth 0.5 in, hill spacing 72 in"
is "$(fact indoor_lead_days)" "17.5" "... indoor lead 14-21 days (17.5)"
is "$(fact seeds_per_lb)" "17600" "... about 1,100 seeds per ounce (17,600 per pound)"
is "$(fact plants_per_hill) $(fact thin_to_in)" "3.5 None" "\"Thin to 3-4 plants\" is read as plants per hill, not as inches"

changed=$(python3 - "$code" <<'PYTHON'
import glob, json, os, sys
sys.path.insert(0, sys.argv[1])
from garden import seedpage
changed = []
for page in sorted(glob.glob(sys.argv[1] + "/seed_ingest_example/*.html")):
    stored = page[:-5] + ".json"
    if not os.path.exists(stored):
        continue
    want = json.load(open(stored, encoding="utf-8"))
    got = seedpage.parse_page(open(page, encoding="utf-8").read(), want["source_url"], today=None)
    for key in ("vendor", "offers", "facts", "found", "missing"):
        if got[key] != want[key]:
            changed.append(os.path.basename(page) + ":" + key)
print(" ".join(changed) or "none")
PYTHON
)
is "$changed" "none" "Other vendors' fixtures still give the same records"

# ---------------------------------------------------------------------------------------------------------------------
# Acceptance for #291: Seed Savers Exchange's product pages give their growing facts. One test per checkbox in the
# ticket's "Anticipated acceptance tests", worded as the box is. Runs the real `garden` command in a throwaway HOME.
#   prove tests/acceptance/0291_seedsavers.t
# ---------------------------------------------------------------------------------------------------------------------
