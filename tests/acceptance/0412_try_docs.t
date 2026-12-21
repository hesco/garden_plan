#!/usr/bin/env bash
# #412: the docs say a try is for coming back to, --clean is for when you're done, and what a try takes from where.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
flat() { tr '\n' ' ' <"$1"; }

plan 5

like "$(flat "$code/.github/pull_request_template.md")" "3\. Leave, come back, clean up.*garden dev try NN. re-enters it.*When you're done with this PR \(not between sessions\).*garden dev try --clean" \
     "The PR template's clean-up step says it is for when you're done with the PR, and that garden dev try NN re-enters in between"

like "$(flat "$code/docs/CONTRIBUTING.md")$(flat "$code/docs/app/feedback.md")" "exit. leaves it and keeps it: .garden dev try N. again comes back to it.*once you're done.*garden dev try 123          # later: back into the same copy.*garden dev try --clean      # when you're done" \
     "docs/CONTRIBUTING.md and docs/app/feedback.md each show leaving and coming back before cleaning up"

like "$(flat "$code/docs/app/Usage.garden.dev.md")" "What a try takes from where\.\*\* From the pull request:.*From the checkout you run .garden dev try. in:.*From your real home:" \
     "docs/app/Usage.garden.dev.md (from its template) says what a try takes from the PR and what from the checkout and venv that run garden dev try"

# The recipe tool still fills step 2 with the new step 3's name.
filled=$(cd "$code" && python3 -c "
from garden import dev_recipe
print(dev_recipe.recipe_section(1, 'THE CHECKS', False, '', None))" 2>&1)
like "$(printf '%s' "$filled" | tr '\n' ' ')" "2\. Check\*\*  THE CHECKS.*3\. Leave, come back, clean up" \
     "garden dev recipe puts the checks in step 2, before the renamed step 3"

# By hand: the master twin PR carries the template and garden dev recipe's change, so every recipe after it reads this way.
skip "By hand: the PR template's change reaches master too (the twin PR)"
