#!/usr/bin/env bash
# Acceptance for #242: the garden gardens page's Exceptions subsection, for when a command doesn't use the open garden.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is. It reads the generated
# page (docs/app/Usage.garden.gardens.md, from its template by `garden docs rebuild`).
# By hand: the release notes' link, .../Usage.garden.gardens.md#exceptions, lands on it on GitHub.
#   prove tests/acceptance/0242_gardens_exceptions.t      or   bash tests/acceptance/0242_gardens_exceptions.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
page="$code/docs/app/Usage.garden.gardens.md"
exceptions=$(sed -n '/^### Exceptions$/,/^### /p' "$page")

plan 4

like "$(printf '%s' "$exceptions" | sed -n '3p')" "^\*\*You opened a garden, but a command used another one\?\*\*" \
     "The garden gardens page has a subsection headed Exceptions (#exceptions); its first sentence orients a reader who arrives by the link"

like "$(printf '%s' "$exceptions" | tr '\n' ' ')" \
     "1\. \*\*.--data-dir DIR.\*\*.*2\. \*\*.GARDEN_HOME.\*\*.*3\. \*\*Another garden's folder\.\*\*.*garden gardens which.*first match wins.*1\. .--data-dir.*5\. the default garden" \
     "It names the three that come first, then the whole order, then garden gardens which to check"

like "$(sed -n '/^## About/,$p' "$page" | grep '^### ' | tr '\n' '|')" \
     "^### Sample gardens\|### Several gardens\|### Opening a garden, per shell\|### Exceptions\|### On the hosted service\|$" \
     "The About section's other parts are subsections too"

like "$(grep 'garden gardens open moms_yard  ' "$page" | head -1) | $(grep -c 'from any folder' "$page")" \
     "from almost any folder \(see Exceptions\) \| 0$" \
     "The command list says from almost any folder (see Exceptions), not from any folder"
# By hand: the release notes link .../Usage.garden.gardens.md#exceptions and land on it.
