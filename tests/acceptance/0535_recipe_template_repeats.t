#!/usr/bin/env bash
# Acceptance for #535: garden dev recipe warns when the checks repeat what the template does: Set up's
# `garden dev try N`, or step 3's `exit` and `garden dev try --clean`.
#   prove tests/acceptance/0535_recipe_template_repeats.t      or   bash tests/acceptance/0535_recipe_template_repeats.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# The warnings garden dev recipe prints for a checks file, without reaching GitHub.
warnings_for() {
    (cd "$code" && python3 -c '
import sys
from garden import dev_recipe
print("\n".join(dev_recipe.template_repeat_warnings(open(sys.argv[1]).read())))' "$1")
}

plan 3

printf '```\ngarden dev try 529\n```\n\n```\nprove x.t\n```\n' > "$tmp/opens.md"
like "$(warnings_for "$tmp/opens.md")" '^WARN line 2: `garden dev try 529` repeats Set up, which already opens the try shell' \
     "garden dev recipe warns, naming the line, when the checks run garden dev try with a PR number: Set up already opens the try shell"

printf '```\nprove x.t\n```\n\n```\nexit\n```\n\n```\ngarden dev try --clean\n```\n' > "$tmp/leaves.md"
like "$(warnings_for "$tmp/leaves.md" | tr '\n' ' ')" "^WARN line 6: .exit. repeats the template's step 3.*WARN line 10: .garden dev try --clean. repeats the template's step 3" \
     "It warns, naming the line, when the checks run exit or garden dev try --clean: the template's step 3 leaves and cleans up, after the docs review"

printf '```\nprove x.t\n```\n\n```\npkill -f garden\n```\n' > "$tmp/fine.md"
is "$(warnings_for "$tmp/fine.md")" "" \
   "A recipe whose checks do neither gets no such warning"
