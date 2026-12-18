#!/usr/bin/env bash
# #326: a PR that changes docs/ gets the steps to inspect those changes by hand, in its recipe.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)

# garden's own Python, to fill a recipe in without reaching GitHub
GARDEN=${GARDEN:-garden}
python=python3
garden_path=$(command -v "$GARDEN" 2>/dev/null)
[ -n "$garden_path" ] && head -1 "$garden_path" | grep -q '^#!.*python' && python=$(head -1 "$garden_path" | sed 's/^#!//')

recipe_for() {
    (cd "$code" && "$python" -c 'import sys
from garden import dev_recipe
print(dev_recipe.recipe_section(7, "the checks", changed_paths=sys.argv[1:]))' "$@")
}

plan 5

with_docs=$(recipe_for garden/plant.py docs/app/install.md docs/app/feedback.md)
without_docs=$(recipe_for garden/plant.py)

like "$(printf '%s' "$with_docs" | tr '\n' ' ')" \
     "what this PR changes in .docs/.*> .docs/app/feedback.md.<br> > .docs/app/install.md.<br>" \
     "garden dev recipe N adds a \"what this PR changes in docs/\" block to the checks of any PR that changes a file under docs/, listing the pages it changes"

steps=$(printf '%s' "$with_docs" | grep -cE "^git diff --stat origin/master\.\.\.HEAD -- docs/$|^    \| grep '\^-\[\^-\]'$|^    \| grep '\^\+\[\^\+\]'$|^git diff origin/master\.\.\.HEAD -- docs/$|^garden docs rebuild$|^git status --short docs/$")
is "$steps" 6 \
   "The block shows, one command per block: the pages changed, every line taken out, every line put in, the whole diff with its context (all from where the PR began on the branch it merges into), then that the generated Usage pages still match their templates"

unlike "$without_docs" "what this PR changes in" \
       "A PR that changes nothing under docs/ gets no such block"

like "$(cd "$code" && "$python" -m garden dev recipe --help 2>&1 | tr -s ' \n' '  ')" "--no-docs-review leave out the steps to inspect" \
     "--no-docs-review leaves the block out"

like "$(grep -c '#326' "$code/.claude/CLAUDE.md") $(grep -c '#326' "$code/.github/pull_request_template.md")" "^[1-9][0-9]* [1-9][0-9]*$" \
     ".claude/CLAUDE.md and the PR template's guidance say so"
