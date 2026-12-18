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

is "$(code_lines "$template" | grep -v '^ *#' | grep -cE '[^ ].*(&&|;) *[^ \\]')" 0 \
   "No line in the PR template's code blocks joins two commands with && or ;: a chain continues with \\, each && starting an indented line"

is "$(code_lines "$template" | grep -cE '^[^#].* #')" 0 \
   "No line in the PR template's code blocks has a comment after a command"

guidance="$(tr -s ' \n' '  ' < "$template") $(tr -s ' \n' '  ' < "$code/.claude/CLAUDE.md")"
is "$(printf '%s' "$guidance" | grep -o 'chain (`&&`)[^.;]*where the logic calls for it' | wc -l)" 2 \
   "The template's guidance and .claude/CLAUDE.md say a chain is fine where the logic calls for it, laid out one command per line"

# garden's own Python, to fill a recipe in without reaching GitHub
GARDEN=${GARDEN:-garden}
python=python3
garden_path=$(command -v "$GARDEN" 2>/dev/null)
[ -n "$garden_path" ] && head -1 "$garden_path" | grep -q '^#!.*python' && python=$(head -1 "$garden_path" | sed 's/^#!//')
section=$(cd "$code" && "$python" -c 'from garden import dev_recipe; print(dev_recipe.recipe_section(7, "garden plant list", reproduce="garden x"))')
like "$(printf '%s' "$section" | tr '\n' ' ')" '# sets up, then opens the try shell garden dev try 7 .*\*\*2\. Check\*\* +garden plant list' \
     "garden dev recipe fills in a PR's recipe from the template as before"
