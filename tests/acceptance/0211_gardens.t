#!/usr/bin/env bash
# Acceptance for #211: several gardens per grower. Before the alpha (Q6), only the folder design: gardens live one
# folder each in Documents/garden_plans, named for the URL-safe form of the garden's name, which garden.toml keeps
# as written (Q1). The `garden gardens` commands (Q2), per-shell opening (Q3) and the rest come after: TODO.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0211_gardens.t      or   bash tests/acceptance/0211_gardens.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" XDG_DOCUMENTS_DIR="$tmp/Documents"
unset GARDEN_HOME
g() { (cd "$tmp" && "$GARDEN" "$@" 2>&1); }
gardens="$tmp/Documents/garden_plans"

plan 10

made=$(g init backyard --non-interactive --no-link)
like "$made" "Creating a garden in $gardens/backyard" "garden init backyard makes Documents/garden_plans/backyard (the platform's gardens folder)"
like "$(g init "Mom's yard" --non-interactive --no-link --no-default)" "Creating \"Mom's yard\" in $gardens/moms_yard" \
     "a garden's name becomes a URL-safe folder name: \"Mom's yard\" -> moms_yard (Q1)"
like "$(cat "$gardens/moms_yard/garden.toml")" "name = \"Mom's yard\"" "and garden.toml keeps the name as written (garden.name)"
is "$(g config paths gardens 2>/dev/null)" "$gardens" "garden config paths gardens prints the gardens folder (#208)"
like "$(g init "$tmp/elsewhere/plot" --name "East plot" --non-interactive --no-link --no-default)" "Creating \"East plot\" in $tmp/elsewhere/plot" \
     "a folder instead of a name puts the garden there, with --name for its name"

TODO="#211 (after the alpha, Q6): garden gardens list|open|which (Q2), opened per shell (Q3)"
ok 1 "garden gardens list shows your gardens, marking the open one, with each one's zone"
ok 1 "garden gardens open NAME, in this shell only (GARDEN_HOME, and the prompt), works on that garden outside its folder"
ok 1 "inside another garden's folder, or with --data-dir or GARDEN_HOME, that garden is used instead"
ok 1 "garden gardens open NAME for a garden not in the list says which ones are, and how to make one (rule 9)"
ok 1 "the list and the open garden are an importable function's data, with JSON routes (#25, #101, #103)"
unset TODO
