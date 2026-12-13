#!/usr/bin/env bash
# Acceptance for #234: `garden log` asks for the details an entry can't do without, when someone is at the terminal;
# an entry about "a planting or a variety" asks which kind first, then which one. One test per checkbox in the
# ticket's "Anticipated acceptance tests", worded as the box is.
# The prompts need a terminal, so these run garden under `script` (util-linux), feeding the answers to it.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0234_log_prompts.t      or   bash tests/acceptance/0234_log_prompts.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
command -v script >/dev/null || { echo "1..0 # SKIP no \`script\` (util-linux) to give garden a terminal"; exit 0; }

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" XDG_DOCUMENTS_DIR="$tmp/Documents"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 NO_COLOR=1
unset GARDEN_HOME GARDEN_OPEN
garden_dir="$tmp/Documents/garden_plans/plot"
g() { (cd "$garden_dir" && "$GARDEN" "$@" 2>&1 </dev/null); }
(cd "$tmp" && "$GARDEN" init plot --non-interactive --no-link >/dev/null 2>&1)

# at_terminal ANSWERS garden-arguments...: run garden at a terminal, typing ANSWERS (one per line; "" = Enter).
at_terminal() {
    local answers=$1
    shift
    local command
    command=$(printf '%q ' cd "$garden_dir")"&& "$(printf '%q ' "$GARDEN" "$@")
    printf '%b' "$answers" | script -qec "$command" /dev/null 2>&1 | tr -d '\r' | sed 's/\x1b\[[0-9;]*m//g'
}

# The shipped short codes (#229): s1 is a variety (Alpine strawberry 'Regina') and also a planting (arugula).
variety_s1=$(g find "Regina" --varieties --json | python3 -c 'import json,sys; print([r["name"] for r in json.load(sys.stdin) if r["code"] == "s0001"][0])')
planting_s1=$(g find arugula --plantings --json | python3 -c 'import json,sys; print([r["name"] for r in json.load(sys.stdin) if r["code"] == "s0001"][0])')

last_entry() {      # last_entry TYPE FIELD...: the newest entry of TYPE, those fields joined by |
    local entry_type=$1
    shift
    g log list --type "$entry_type" --json | python3 -c '
import json, sys
entry = json.load(sys.stdin)[-1]
print("|".join(str(entry[field]) for field in sys.argv[1:]))' "$@"
}

plan 8

out=$(at_terminal '2\nlb\n' log harvest --variety s1)
like "$(printf '%s' "$out" | tr '\n' ' ')" \
     "How much \(its weight, or a count\)\?: .*In what unit .*\?: .*logged harvest, .*; 2 lb \(907\.185 g\)" \
     "At a terminal, garden log harvest --variety CODE asks how much and in what unit, and logs the answers"

out=$(at_terminal '' log harvest 1.5 lb --variety s1)
like "$(printf '%s' "$out" | grep -c '?:') $(printf '%s' "$out" | tr '\n' ' ')" "^0 .*logged harvest, .*; 1\.5 lb" \
     "A detail given as a plain word or an option isn't asked for"

out=$(at_terminal '\n\n\n\n' log germinate)
germinate_id=$(printf '%s' "$out" | sed -n 's/.*(id \([0-9a-f]*\)).*/\1/p' | head -1)
like "$(printf '%s' "$out" | grep -c '^WARN .*To correct it: garden log germinate \.\.\. --supersedes') $(at_terminal '' log thin </dev/null | grep -c '^WARN')" \
     "^3 1$" \
     "Pressing Enter at every prompt (or Ctrl-D) records the entry anyway, with one WARN per missing detail and the --supersedes command to correct it"

piped=$(g log harvest)
answered_yes=$(at_terminal '' log feed --yes)
like "$(printf '%s\n%s' "$piped" "$answered_yes" | grep -c '?:') | $(printf '%s' "$piped" | grep -c '^WARN') $(printf '%s' "$answered_yes" | grep -c '^WARN')" \
     "^0 \| 3 1$" \
     "Without a terminal, or with --yes, nothing is asked; the same warnings"

at_terminal 'x\nv\ns1\n' log fail 'frost got it' >/dev/null
as_variety=$(last_entry fail variety variety_code planting)
at_terminal 'planting\ns1\n' log fail 'bolted' >/dev/null
as_planting=$(last_entry fail planting planting_code variety)
is "$as_variety / $as_planting" "$variety_s1|s0001|None / $planting_s1|s0001|None" \
   "An entry about \"a planting or a variety\" asks which kind first (planting/variety, or p/v), then which one. A code is looked up among that kind only (s1 the variety is not s1 the planting), and the entry keeps it in that kind's column, with its code"

out=$(at_terminal '\n' log thin)
like "$(printf '%s' "$out" | grep -c '\[\]') $(printf '%s' "$out" | grep -c 'A planting or a variety? (planting/variety): ')" "^0 1$" \
     "A prompt with no default shows no empty []"

g log germinate 24 18 --planting s1 --supersedes "$germinate_id" >/dev/null
like "$(last_entry germinate supersedes planting_code)" "^$germinate_id[0-9a-f-]*\|s0001$" \
     "--supersedes ID corrects an entry that was missing details"

retract_id=$(last_entry harvest id)
out=$(at_terminal 'n\n' log retract "$retract_id")
like "$(printf '%s' "$out" | tr '\n' ' ') | $(g log retract "$retract_id" --yes | tr '\n' ' ')" \
     "Retract .* \| .*retract" \
     "garden log retract ID asks before it acts, unless --yes"
