#!/usr/bin/env bash
# Acceptance for #51 (frost dates by elevation), step 1 (PR #93): the frost station's elevation is in the postal
# tables and shown wherever the frost dates are. Runs the real `garden` command (GARDEN=/path/to/garden to choose one)
# in a throwaway HOME; never your own garden.
#   prove tests/acceptance/51_station_elevation.t      or   bash tests/acceptance/51_station_elevation.t
# Needs the postal-code tables, built by `garden site build` with #93 (they gain an elev_m column); skipped without.
# Not here: "tables built before this still work and show no elevation" needs older tables in garden's own data
# folder, which a test mustn't replace; tests/unit/test_site.py checks it (SiteLookupTest.test_describe_units).
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

plan 6

lookup=$(g site lookup 30213)
code=$(g config paths | sed -n 's/^ *program (code) *//p')       # the tables are in the program's data/zones
stations="$code/data/zones/us_frost_stations.csv"
if [ ! -f "$stations" ]; then
    for i in 1 2 3 4; do skip "no site tables: run garden site build"; done
elif ! head -1 "$stations" | tr ',' '\n' | grep -qx elev_m; then
    # Tables built before #93 have no elevation column, and garden-try copies yours from your checkout.
    for i in 1 2 3 4; do skip "site tables built before #93 (no elev_m column): run garden site build with this code"; done
else
    like "$lookup" '^station_elevation_m +[0-9]' "after garden site build, site lookup 30213 prints station_elevation_m"
    init=$(g init "$tmp/g" --postal 30213 --non-interactive --no-default --no-link)
    like "$init" ' away, at [0-9]+ ft\.' "init --postal says '… away, at N ft'"
    cd "$tmp/g" || exit 1
    like "$(g config zone)" ' away, at [0-9]+ ft\.' "config zone says '… away, at N ft'"
    g config set units.system metric >/dev/null
    like "$(g config zone)" ' km away, at [0-9]+ m\.' "with metric units: '… km away, at N m'"
fi

# ---------------------------------------------------------------- #51, still open
TODO="#51: the ZIP code's own elevation, from a source with suitable terms"
like "$lookup" '^elevation_m +[0-9]' "site lookup prints the postal code's own elevation"
TODO="#51: prefer stations within 150 m of the garden's elevation, or an estimate labelled as such (rule 8)"
like "$lookup" 'elevation (matched|estimated)' "frost dates come from a station at a similar elevation, or say they are estimated"
TODO=
