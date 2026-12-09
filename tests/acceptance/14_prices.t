#!/usr/bin/env bash
# Acceptance for #14's `garden prices` (PR #84): what each crop sells for per market, the research gaps, and setting a
# price you found (provenance "user"). Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the
# 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/14_prices.t      or   bash tests/acceptance/14_prices.t
# By hand: the report's value tables use the new price (garden report build, then the variety's page).
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
fixture="$here/../fixtures/garden_plan_2027.ods"

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
kale="Kale (variety TBD)"

plan 8

list=$(g prices list)
like "$(printf '%s\n' "$list" | head -1)" "variety \(US\\\$ per lb\) +wholesale +retail +farmers mkt" "prices list: per crop, per market"
is "$(printf '%s\n' "$list" | wc -l)" 59 "every crop is listed"
like "$(printf '%s\n' "$list" | tail -1)" "farmers-market PLACEHOLDER \(estimated from wholesale\)" "placeholders are marked as estimates (rule 8)"
is "$(g prices list --missing farmers-market | wc -l)" 39 "--missing farmers-market lists only the gaps"

like "$(g prices set "$kale" retail 4.50 --source "Fayetteville market, 2026-12-05" -y)" \
     "Set Kale \\(variety TBD\\) retail: \\\$1\.49 for 1 lb -> \\\$4\.5 for 1 lb" "prices set records the price you found"
like "$(g prices list | grep "^Kale (variety")" " 4\.50 " "the list shows it"
is "$(g data sql "SELECT provenance FROM provenance WHERE key = '$kale' AND \"column\" = 'retail_price_usd'" | tail -1)" "user" \
   "with provenance 'user'"
like "$(g prices list --sources | grep -A3 "^Kale (variety")" "retail: Fayetteville market, 2026-12-05" "and its source"
# Unit tests: tests/unit/test_prices.py
