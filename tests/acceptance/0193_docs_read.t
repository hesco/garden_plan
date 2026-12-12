#!/usr/bin/env bash
# Acceptance for #193: `garden docs` reads the documentation library in the terminal, from docs/INDEX.md.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0193_docs_read.t      or   bash tests/acceptance/0193_docs_read.t
# By hand: with Textual installed (it comes with `pip install -e .`, #201), `garden docs` at a terminal shows rendered pages; a link opens
# its page, Backspace returns, the table of contents jumps, q quits. Without a terminal it prints the page instead.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { (cd "$tmp" && "$GARDEN" "$@" 2>&1); }

plan 10

like "$(g docs | head -1; g docs index | head -1)" "^# garden's documentation" "garden docs opens docs/INDEX.md (printed, without a terminal)"
is "$(g docs index)" "$(g docs)" "and so does garden docs index (the maintainer, 23:13)"
like "$(g docs app | head -1)" "^# Using garden$" "garden docs app opens the application docs' index (docs/app/README.md, since #184)"
is "$(g docs ag_science | head -1; g docs dev | head -1)" "# Growing science
# Developing garden" "garden docs ag_science and garden docs dev open their parts' indexes (docs/ag_science/, docs/dev/)"
like "$(g docs claude | head -1)" "^# Claude's notes$" "garden docs claude opens the Claude notes' index (.claude/index.md, since #175)"
like "$(g docs rebuild --check | tail -1)" "^ok +all [0-9]+ pages are up to date" "garden docs rebuild keeps working as before"

listed=$(g docs --list)
like "$listed" "^  Growing through winter +docs/ag_science/winter\.md$" "garden docs --list prints the library: each page's title and path"
like "$(printf '%s' "$listed" | grep -c '^  ')" "^[1-9][0-9]+$" "(every page the index links)"

if "$python" -c "import textual" 2>/dev/null; then
    skip "Textual is installed here: its viewer is checked by hand (see the top of this file)"
elif command -v script >/dev/null; then
    viewed=$(cd "$tmp" && PAGER=cat script -qec "'$GARDEN' docs dev" /dev/null 2>&1 | tr -d '\r')
    like "$(printf '%s' "$viewed" | tr '\n' ' ')" "pip install textual.*# Developing garden" \
         "at a terminal without Textual: says how to install it, then shows the page in the pager"
else
    skip "no 'script' command to give garden a terminal"
fi

unreached=$(cd "$code" && "$python" -c "from garden import docs_read; u, b = docs_read.unreachable_and_broken(); print(len(u), len(b))")
is "$unreached" "0 0" "every page is reached from docs/INDEX.md, and every link goes to a page that exists"
