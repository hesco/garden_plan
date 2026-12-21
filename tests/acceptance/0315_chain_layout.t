#!/usr/bin/env bash
# #315: the PR template's commands laid out for a reviewer: chains one command per line, comments on their own line.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
template="$code/.github/pull_request_template.md"

# the lines inside the template's code blocks
code_lines() {
    awk '/^```/ { inside = !inside; next } inside' "$1"
}

plan 4

# a chained line is short and plain, or it isn't chained: no pipe, no $( ), nothing over 100 characters beside an &&
chained=$(code_lines "$template" | grep -v '^ *#' | grep -E '[^ ].*(&&|;) *[^ \\]')
long_chains=$(printf '%s\n' "$chained" | grep -E '\||\$\(|^.{101,}' | grep -c .)
is "$long_chains $(code_lines "$template" | grep -c 'cd ~/sandbox/garden_plan && git checkout master && git pull')" "0 1" \
   "A short chain of plain commands may sit on one line; no line in the PR template's code blocks chains commands whose parts are long (a pipe, a command substitution, over 100 characters)"

is "$(code_lines "$template" | grep -cE '^[^#].* #')" 0 \
   "No line in the PR template's code blocks has a comment after a command"

guidance="$(tr -s ' \n' '  ' < "$template") $(tr -s ' \n' '  ' < "$code/.claude/CLAUDE.md")"
short_ones=$(printf '%s' "$guidance" | grep -oE 'a short one (of plain commands )?may sit on one line' | wc -l)
long_ones=$(printf '%s' "$guidance" | grep -oE 'goes one command per line' | wc -l)
regexes=$(printf '%s' "$guidance" | grep -oE 'a long or complicated regular expression gets a line of its own' | wc -l)
is "$short_ones $long_ones $regexes" "2 2 2" \
   "The template's guidance and .claude/CLAUDE.md say a short chain of plain commands is fine on one line, a chain of long parts goes one command per line, and a long or complicated regular expression gets a line of its own"

# garden's own Python, to fill a recipe in without reaching GitHub
GARDEN=${GARDEN:-garden}
python=python3
garden_path=$(command -v "$GARDEN" 2>/dev/null)
[ -n "$garden_path" ] && head -1 "$garden_path" | grep -q '^#!.*python' && python=$(head -1 "$garden_path" | sed 's/^#!//')
section=$(cd "$code" && "$python" -c 'from garden import dev_recipe; print(dev_recipe.recipe_section(7, "garden plant list", reproduce="garden x"))')
like "$(printf '%s' "$section" | tr '\n' ' ')" 'Set up, then open the try shell: +``` garden dev try 7 ``` .*\*\*2\. Check\*\* +garden plant list' \
     "garden dev recipe fills in a PR's recipe from the template as before (the try line alone in its block since #447)"
