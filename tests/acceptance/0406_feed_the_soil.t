#!/usr/bin/env bash
# #406: docs/ag_science/feed_the_soil.md, feeding the soil so it can feed us.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
page="$code/docs/ag_science/feed_the_soil.md"
text=$(tr '\n' ' ' <"$page")

plan 7

like "$(tr '\n' ' ' <"$code/docs/ag_science/README.md")" "\(feed_the_soil\.md\)" \
     "docs/ag_science/feed_the_soil.md exists and is listed in docs/ag_science/README.md"
like "$text" "## 1\. The principle.*food web.*roots.*nutrients" \
     "It explains the principle: the soil's living community feeds on roots, residue and organic matter, and in turn makes nutrients available to plants"
like "$text" "## 2\. The soil health principles.*plant diversity.*Disturb the soil less.*Keep plants growing.*Keep the soil covered.*In grow bags and beds" \
     "It sets out the USDA NRCS soil health principles, and what each means in grow bags and beds"
like "$text" "## 3\. Organic matter, and compost.*What compost doesn't do alone" \
     "It covers compost and organic matter: what they do, what they don't (compost alone rarely carries a crop through a season)"
like "$text" "## 4\. The soil in a grow bag.*Reusing last year's mix" \
     "It covers reusing and refreshing potting mix in grow bags"

missing=$(cd "$code" && python3 -c "
import re
text = open('$page').read()
defined = set(re.findall(r'^\[\^([\w-]+)\]:', text, re.M))
used = set(re.findall(r'\[\^([\w-]+)\](?!:)', text))
print(' '.join(sorted(used - defined)) or 'none', 'notice' if 'Not yet reviewed by the maintainer' in text else 'NO-NOTICE')")
is "$missing" "none notice" \
   "Every claim links its source; the page carries the \"not yet reviewed\" notice"
like "$text" "## In garden.*garden log feed.*garden log amend.*garden log mulch.*garden log soil-test.*organic matter" \
     "It ties back to garden: garden log feed, amend, mulch and soil-test (organic matter)"
