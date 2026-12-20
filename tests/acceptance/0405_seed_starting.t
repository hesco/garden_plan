#!/usr/bin/env bash
# #405: docs/ag_science/seed_starting.md, starting seeds indoors.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
page="$code/docs/ag_science/seed_starting.md"
text=$(tr '\n' ' ' <"$page")

plan 8

like "$(tr '\n' ' ' <"$code/docs/ag_science/README.md")" "\(seed_starting\.md\)" \
     "docs/ag_science/seed_starting.md exists and is listed in docs/ag_science/README.md"
like "$text" "## 1\. Damping-off.*Pythium.*What it isn't.*Avoiding it" \
     "It covers damping-off: what causes it, how to tell it from look-alikes, and how to avoid it"
like "$text" "## 2\. Pasteurizing.*180 °F.*30 minutes.*Why those numbers.*linderman.*ahdb.*ucdavis" \
     "It gives a recipe for pasteurizing a seed-starting mix at home, with links to the research behind the temperatures"
like "$text" "## 3\. To soak or not to soak.*Seeds that benefit.*Seeds that don't need it.*imbibitional chilling injury" \
     "It says when pre-soaking seeds helps, when it's unnecessary, and when it can harm (cold water on dry bean seed)"
like "$text" "## 4\. Warmth for germination.*Minimum °F \| Optimum °F \| Maximum °F.*## 5\. A cooler room" \
     "It covers warmth for germination (minimum, optimum, maximum soil temperatures), and how cool a room suits seedlings once they're up"
like "$text" "## 6\. Light.*Hours\..*How close\..*What kind\." \
     "It covers supplementing a window with artificial light: how much, how long, how close"

# Every footnote used is defined, and the page carries the notice.
missing=$(cd "$code" && python3 -c "
import re, sys
text = open('$page').read()
defined = set(re.findall(r'^\[\^([\w-]+)\]:', text, re.M))
used = set(re.findall(r'\[\^([\w-]+)\](?!:)', text))
print(' '.join(sorted(used - defined)) or 'none', 'notice' if 'Not yet reviewed by the maintainer' in text else 'NO-NOTICE')")
is "$missing" "none notice" \
   "Every claim links its source; the page carries the \"not yet reviewed\" notice the other ag_science pages carry"
like "$text" "## In garden.*garden log seed-start.*garden log germinate.*days_to_germinate.*indoor_lead_days" \
     "It ties back to garden: garden log seed-start and germinate (sown, up), and the varieties' germination and lead-time columns"
