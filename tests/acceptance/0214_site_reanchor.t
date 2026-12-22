#!/usr/bin/env bash
# Acceptance for #40 (re-anchor the plan when the site changes; report moved plantings), plus the #8 postal lookup.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) in a throwaway HOME; never your own garden.
#   prove tests/acceptance/          or   bash tests/acceptance/0214_site_reanchor.t
# #40 is built: no TODO items are left (tap.sh still supports TODO= for the next spec).
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
# the example site's postal code; needs data/zones from `garden site build`
example_postal=66044
tables=$("$GARDEN" site lookup "$example_postal" 2>/dev/null)
spring_frost_30=$(echo "$tables" | grep -o 'last_spring_frost *[0-9][0-9]-[0-9][0-9]' | grep -o '[0-9-]*$')

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }
setting() { g data sql "SELECT b FROM settings WHERE a='$1'" | tail -n 1; }

plan 26

# ---------------------------------------------------------------- #8: postal lookup (needs the site tables)
if [ -n "$tables" ]; then
    like "$tables" 'zone +[0-9]+[ab]' "lookup $example_postal: its zone"
    like "$tables" 'last_spring_frost +[0-9][0-9]-[0-9][0-9]' "lookup $example_postal: a last spring frost at 30 %"
    spring_frost_10=$(g site lookup "$example_postal" --probability 10 | grep -o 'last_spring_frost *[0-9][0-9]-[0-9][0-9]' | grep -o '[0-9-]*$')
    later=$([ "$spring_frost_10" \> "$spring_frost_30" ] && echo later || echo "not later: $spring_frost_10")
    is "$later" "later" "lookup $example_postal at 10 %: a later last spring frost than at 30 %"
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

list=$(g plant list --dates)
like "$list" 'beets\|LSF27\|-28\|direct.*2027-02-20' "plant list --dates: Beets #1 sown 2027-02-20 (LSF27 - 28)"

# ---------------------------------------------------------------- report, dry run
before=$(cat garden.toml)
out=$(g config set site.last_spring_frost 04-01 --dry-run)
ok $? "config set site.last_spring_frost 04-01 --dry-run"
like "$out" '"03-20" -> "04-01"' "shows the setting's old and new value"
like "$out" 'LSF27 +2027-03-20 -> 2027-04-01 +\(\+12 days\)' "shows the LSF27 anchor moving 12 days"
like "$out" 'Plantings that move \(3\)' "counts the 3 LSF27 plantings that move"
like "$out" 'beets\|LSF27\|-7\|direct.*sow 2027-03-13 -> 2027-03-25' "lists Beets #2: sow 2027-03-13 -> 2027-03-25"
unlike "$out" 'FFF27\|' "does not list FFF27 plantings"
is "$(cat garden.toml)" "$before" "dry run: garden.toml unchanged"
is "$(setting LSF27)" "2027-03-20" "dry run: Settings unchanged"

# ---------------------------------------------------------------- planted rows stay; apply
g plant status 'beets|LSF27|-28|direct' --set seeded --date 2027-02-20 --yes >/dev/null
ok $? "Beets #1 recorded as seeded on 2027-02-20"
g data dump >/dev/null
out=$(g config set site.last_spring_frost 04-01 </dev/null); code=$?
is "$code" "3" "no terminal and no --yes: writes nothing, exit 3"
out=$(g config set site.last_spring_frost 04-01 --yes)
like "$out" 'Not moved: 1 already planted' "the seeded Beets row is reported as not moved"
is "$(setting LSF27)" "2027-04-01" "Settings: LSF27 is now 2027-04-01"
like "$(g plant list --dates)" 'beets\|LSF27\|-7\|direct.*2027-03-25' "Beets #2 now sown 2027-03-25"
g data dump --check >/dev/null
ok $? "text dump matches the database after the change"

# ---------------------------------------------------------------- zone alone moves nothing; same value is a no-op
out=$(g config set site.zone 7b --yes)
like "$out" 'no planting dates move' "a zone change alone says no dates move"
g config set site.zone 7b --yes >/dev/null; is "$?" "3" "setting the same value again: exit 3, nothing to do"

# ---------------------------------------------------------------- config zone (postal lookup) uses the same report
if [ -n "$tables" ]; then
    like "$(g config zone --postal "$example_postal" --dry-run)" "LSF27 +2027-04-01 -> 2027-$spring_frost_30" \
        "config zone --postal $example_postal shows LSF27 moving to the looked-up $spring_frost_30"
else
    skip "no site tables: run garden site build"
fi
