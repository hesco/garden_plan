#!/usr/bin/env bash
# Acceptance for #47 (PR #68): garden init's answers (perennials, start from, bag sizes) shape `garden plant templates`.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never
# your own garden. Each `garden config set` writes the throwaway garden's garden.toml, as init's questions would.
#   prove tests/acceptance/0047_init_answers.t      or   bash tests/acceptance/0047_init_answers.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
fixture="$here/../fixtures/garden_plan_2027.ods"
python=$(dirname "$GARDEN")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
tomato="Tomato (indeterminate, variety TBD)"

plan 14
starred() { g plant templates | grep -o "\\*[A-Z0-9]*/$1" | wc -l; }      # starred METHOD: windows marked preferred

# The point: garden init's own answers change what later commands offer.
g init "$tmp/plain" --non-interactive --no-default --no-link --year 2027 >/dev/null
g init "$tmp/mine" --non-interactive --no-default --no-link --year 2027 --perennials no --start-from seed >/dev/null
starred_in() { (cd "$1" && g plant templates | grep -o "\\*[A-Z0-9]*/transplant" | wc -l); }
is "$(cd "$tmp/plain" && g plant templates | grep -c Tree) $(cd "$tmp/mine" && g plant templates | grep -c Tree)" "2 0" \
   "a garden made with init --perennials no offers no perennials; one with the defaults offers the tree kale and collards"
like "$(( $(starred_in "$tmp/plain") - $(starred_in "$tmp/mine") ))" "^[1-9][0-9]*$" \
     "and with --start-from seed, fewer transplant windows are marked preferred"

# Each answer on its own: config set changes the setting init's question writes.
is "$(g plant templates | grep -c Tree)" 2 "(with perennials on, the default, the tree kale and tree collards are listed)"
g config set growing.perennials no >/dev/null
is "$(g plant templates | grep -c Tree)" 0 "with perennials = no, perennial windows are hidden"
is "$(g plant templates --all | grep -c Tree)" 2 "and listed by --all"
like "$(g plant templates --all | grep -A1 '^[su][0-9]* *Tree collards')" "left out: perennial \(garden.toml: perennials = no\)" \
     "as left out, with that reason"

transplant_with_both=$(starred transplant)
direct_with_both=$(starred direct)
g config set growing.start_from seed >/dev/null
# fewer starred, by however many crops offer both: the count follows the shipped data (#331)
transplant_with_seed=$(starred transplant)
like "$((transplant_with_both - transplant_with_seed))" "^[1-9][0-9]*$" \
   "with start_from = seed, direct-sow windows come first: transplant windows lose their * (where direct sowing is offered)"
like "$(g plant templates | grep '^[su][0-9]* *Bok choy')" "\*NOW26/direct, LSF27/transplant, \*FFF27/direct" "(Bok choy's LSF27 transplant among them)"
g config set growing.start_from starts >/dev/null
direct_with_starts=$(starred direct)
like "$((direct_with_both - direct_with_starts))" "^[1-9][0-9]*$" \
     "with start_from = starts, the other way round: direct windows lose theirs"
g config set growing.start_from seed >/dev/null
like "$(g plant templates "Sweet potato (slips, variety TBD)")" "! grown from slips, not seed: you will need to buy or root them" \
     "a slip crop warns that you'll need to buy plants"

g config set growing.bag_sizes "5, 7" >/dev/null
tomato_templates=$(g plant templates "$tomato")
like "$tomato_templates" "! grows best in 20 gal bags, a size you do not have yet: on your shopping list" \
     "a crop whose best bag size you don't own says so, and puts it on your shopping list"
unlike "$tomato_templates" "(^|[^0-9])[57] gal" "never a smaller bag"

choices=$("$python" -c 'from garden import db, plant
connection = db.connect("data", readonly=True)
choices = plant.template_choices(connection, plant.growing_preferences("data"))
left_out = [choice for choice in choices if not choice["included"]]
print(len(choices), len(left_out), left_out[0]["reasons"][0])' 2>&1)
# one choice per crop and window in the shipped templates, however many there are (#331)
windows=$("$python" -c 'from garden import db
connection = db.connect("data", readonly=True)
print(connection.execute("SELECT COUNT(*) FROM (SELECT DISTINCT crop, anchor, start_method FROM planting_templates)").fetchone()[0])' 2>&1)
like "$choices" "^$windows [1-9][0-9]* " "plant.template_choices() returns the same judgements as data, for a GUI"
like "$choices" "perennial \(garden.toml: perennials = no\)$" "with each one's reason"
