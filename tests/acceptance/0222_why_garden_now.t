#!/usr/bin/env bash
# Acceptance for #222: the maintainer's essay, "Why this application? Why now?", in the docs and linked from where a
# newcomer looks. The release notes' paragraph is a by-hand check (the notes live on GitHub's release page).
#   prove tests/acceptance/0222_why_garden_now.t      or   bash tests/acceptance/0222_why_garden_now.t
# By hand: the release's notes on GitHub carry a paragraph or two from the essay, and link to it.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
essay="$code/docs/app/why_garden_now.md"
GARDEN=${GARDEN:-garden}
python=$(dirname "$(command -v "$GARDEN" 2>/dev/null || echo /usr/bin/python3)")/python3
[ -x "$python" ] || python=python3

plan 3

like "$(head -1 "$essay") / $(grep -c 'This application is intended to help people feed themselves\.' "$essay") / $(tail -1 "$essay")" \
     "^# Why this application\? Why now\? / 1 / I hope you find it useful\.$" \
     "docs/app/why_garden_now.md holds the maintainer's essay"
linked=$(for page in README.md docs/INDEX.md docs/app/README.md docs/app/getting_started.md; do
    grep -q 'why_garden_now\.md' "$code/$page" && echo "$page"; done | tr '\n' ' ')
is "$linked" "README.md docs/INDEX.md docs/app/README.md docs/app/getting_started.md " \
   "it's linked from the README, docs/INDEX.md, docs/app/README.md and the getting-started page"
like "$(cd "$code" && "$python" -c 'from garden import docs_read; unreached, broken = docs_read.unreachable_and_broken(); print("why_garden_now" in " ".join(page for _, _, page in docs_read.library()), len(unreached), len(broken))')" \
     "^True 0 0$" "garden docs reaches it, and every page is still reached with no broken link"
