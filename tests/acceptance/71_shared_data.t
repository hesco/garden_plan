#!/usr/bin/env bash
# Acceptance for #71 (send your corrections to the shared data back to the project; PR #86): export-shared writes a
# patch of only the shared data that differs from what the program shipped, flags estimates, and import-shared applies
# it in a checkout, refusing changes whose old value no longer matches.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) in a throwaway HOME; never your own garden,
# and the import goes into a throwaway copy of the program's shared data, never your checkout.
#   prove tests/acceptance/71_shared_data.t      or   bash tests/acceptance/71_shared_data.t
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
code=$(g config paths | sed -n 's/^ *program (code) *//p')
checkout="$tmp/checkout"                       # stands in for a maintainer's code checkout
mkdir -p "$checkout" && cp -r "$code/data" "$checkout/data" && rm -rf "$checkout/data/local"

plan 11

# ---------------------------------------------------------------- export
like "$(g data export-shared)" "nothing to send" "a garden with no corrections has nothing to send"
g seed rename "Arugula 'Wild Rocket'" "Arugula 'Wild Rocket' (Baker Creek)" -y >/dev/null
out=$(g data export-shared)
like "$out" "varieties +1 added, 0 changed, 1 removed" "after a rename: the patch holds the variety's change"
patch=$(ls data/local/out/shared-data-patch-*.json 2>/dev/null | head -1)
ok $([ -n "$patch" ]; echo $?) "the patch is written to data/local/out/shared-data-patch-DATE.json"
unlike "$(cat "$patch")" '"plantings"' "your plan (data/local/) is never in the patch"
like "$out" "added row\(s\) hold estimated values \(flagged in the patch\)" "estimated rows are flagged (rule 8)"
like "$(cat "$patch")" '"_estimated": true' "the flag is in the patch itself"

# ---------------------------------------------------------------- import into a checkout
before=$(md5sum "$checkout/data/crops/varieties.csv")
like "$(g --data-dir "$checkout/data" --dry-run data import-shared "$patch")" "Would apply 2 change\(s\) to varieties" \
     "--dry-run shows what would change"
is "$(md5sum "$checkout/data/crops/varieties.csv")" "$before" "--dry-run changes nothing"
g --data-dir "$checkout/data" data import-shared "$patch" -y >/dev/null
like "$(cat "$checkout/data/crops/varieties.csv")" "Arugula 'Wild Rocket' \(Baker Creek\)" "without --dry-run it applies the patch"

# ---------------------------------------------------------------- a conflict
rm -rf "$checkout/data" && cp -r "$code/data" "$checkout/data" && rm -rf "$checkout/data/local"
sed -i "/^[0-9]*,Arugula 'Wild Rocket',/s/,40,21,/,41,21,/" "$checkout/data/crops/varieties.csv"    # changed here since (days 40 -> 41)
conflict=$(g --data-dir "$checkout/data" data import-shared "$patch" -y); status=$?
like "$conflict" "WARN +varieties Arugula 'Wild Rocket': removed in the patch, but changed here" \
     "a row changed since the patch was made is refused, row by row"
is "$status" 4 "and the import says there were problems (exit 4)"
# Unit tests (not repeated here): python3 -m unittest tests.unit.test_shared_patch
