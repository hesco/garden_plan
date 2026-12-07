#!/usr/bin/env bash
# Acceptance for #40 (re-anchor the plan when the site changes; report moved plantings), plus the #8 postal lookup.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) in a throwaway HOME; never your own garden.
#   prove tests/acceptance/          or   bash tests/acceptance/site_reanchor.t
# Items #40 has not built yet are marked TODO: they report "not ok ... # TODO" and prove still passes.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
tables=$("$GARDEN" site lookup 30291 2>/dev/null)          # needs data/zones from `garden site build`

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }
setting() { g data sql "SELECT b FROM settings WHERE a='$1'" | tail -n 1; }

plan 26

# ---------------------------------------------------------------- #8: postal lookup (needs the site tables)
if [ -n "$tables" ]; then
    like "$tables" 'zone +8a' "lookup 30291: zone 8a"
    like "$tables" 'last_spring_frost +03-23' "lookup 30291: last spring frost 03-23 at 30 %"
    like "$(g site lookup 30291 --probability 10)" 'last_spring_frost +04-04' "lookup 30291 at 10 %: 04-04"
    like "$(g site lookup 96813)" 'frost +rare' "lookup 96813 (Honolulu): freezes rare, no dates"
else
    for i in 1 2 3 4; do skip "no site tables: run garden site build"; done
fi

# ---------------------------------------------------------------- a garden with Beets on LSF27 and FFF27
out=$(g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 \
      --last-spring-frost 03-20 --first-fall-frost 11-15)
ok $? "init a 2027 garden, frost 03-20 / 11-15"
cd "$tmp/g" || exit 1
is "$(setting LSF27)" "2027-03-20" "Settings: LSF27 is 2027-03-20"
g plant enable "Beets (variety TBD)" --window LSF27 --bags 2 --yes >/dev/null
ok $? "enable Beets on LSF27 (offsets -28, -7, +14)"
g plant enable "Beets (variety TBD)" --window FFF27 --bags 2 --yes >/dev/null
ok $? "enable Beets on FFF27"

TODO="#40: planting dates in Python"
list=$(g plant list --dates)
like "$list" 'beets\|LSF27\|-28\|direct.*2027-02-20' "plant list --dates: Beets #1 sown 2027-02-20 (LSF27 - 28)"
TODO=

# ---------------------------------------------------------------- report, dry run
before=$(cat garden.toml)
out=$(g config set site.last_spring_frost 04-01 --dry-run)
ok $? "config set site.last_spring_frost 04-01 --dry-run"
like "$out" '"03-20" -> "04-01"' "shows the setting's old and new value"
TODO="#40: report"
like "$out" 'LSF27 +2027-03-20 -> 2027-04-01 +\(\+12 days\)' "shows the LSF27 anchor moving 12 days"
like "$out" 'Plantings that move \(3\)' "counts the 3 LSF27 plantings that move"
like "$out" 'beets\|LSF27\|-7\|direct.*sow 2027-03-13 -> 2027-03-25' "lists Beets #2: sow 2027-03-13 -> 2027-03-25"
TODO=
unlike "$out" 'FFF27\|' "does not list FFF27 plantings"
is "$(cat garden.toml)" "$before" "dry run: garden.toml unchanged"
is "$(setting LSF27)" "2027-03-20" "dry run: Settings unchanged"

# ---------------------------------------------------------------- planted rows stay; apply
g plant status 'beets|LSF27|-28|direct' --set seeded --date 2027-02-20 --yes >/dev/null
ok $? "Beets #1 recorded as seeded on 2027-02-20"
g data dump >/dev/null
TODO="#40: confirmation"
out=$(g config set site.last_spring_frost 04-01 </dev/null); code=$?
is "$code" "3" "no terminal and no --yes: writes nothing, exit 3"
TODO=
out=$(g config set site.last_spring_frost 04-01 --yes)
TODO="#40: apply"
like "$out" 'Not moved: 1 already planted' "the seeded Beets row is reported as not moved"
is "$(setting LSF27)" "2027-04-01" "Settings: LSF27 is now 2027-04-01"
like "$(g plant list --dates)" 'beets\|LSF27\|-7\|direct.*2027-03-25' "Beets #2 now sown 2027-03-25"
TODO=
g data dump --check >/dev/null
ok $? "text dump matches the database after the change"

# ---------------------------------------------------------------- zone alone moves nothing; same value is a no-op
out=$(g config set site.zone 7b --yes)
TODO="#40: zone note"
like "$out" 'no planting dates move' "a zone change alone says no dates move"
TODO=
g config set site.zone 7b --yes >/dev/null; is "$?" "3" "setting the same value again: exit 3, nothing to do"

# ---------------------------------------------------------------- config zone (postal lookup) uses the same report
if [ -n "$tables" ]; then
    TODO="#40: config zone report"
    like "$(g config zone --postal 30291 --dry-run)" 'LSF27 +2027-04-01 -> 2027-03-23' \
        "config zone --postal 30291 shows LSF27 moving to the looked-up 03-23"
    TODO=
else
    skip "no site tables: run garden site build"
fi
