#!/usr/bin/env bash
# Acceptance for #378: what's merged or closed leaves @hesco's to-do lists on the roadmap (#81), by the tool.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0378_roadmap_prune.t      or   bash tests/acceptance/0378_roadmap_prune.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN
g() { (cd "$tmp" && "$GARDEN" "$@" 2>&1 </dev/null); }

cat > "$tmp/roadmap.md" <<'EOF2'
<a id="merges"></a>

## Where work merges

- A ticket merged into its branch stays open (#300, in prose).

### Ready for master: from `cli_client`

- #253 (code coverage)
- ~~#365~~ (the roadmap tool)

<a id="next"></a>

## Your next actions

### Infrastructure

1. **~~#375~~** (the roadmap tool, into master)
2. **#376** (still open)

### cli_client

1. **The #145 chain**
   - ~~#258~~ (the test)
2. #340 (open; mentions ~~#337~~ further on)

### Done since 2026-12-17

- ~~#330~~ merged

<a id="tickets"></a>

## Open tickets by kind

**Planning model**

- ~~#212~~

<a id="prs"></a>

## Open pull requests

**Infrastructure**

- ~~#375~~ (#365)

<a id="claude"></a>

## Claude: working on now

- ~~#365~~: the waiting list

<a id="early"></a>

## For early adopters

- ~~#375~~ in an untouched section
EOF2

plan 7

body=$(g dev roadmap --body "$tmp/roadmap.md" prune --closed 365,375,258,337,330,300,212)
said=$(g dev roadmap --body "$tmp/roadmap.md" prune --closed 365,375,258,337,330,300,212 --dry-run)

like "$(printf '%s' "$body" | grep -c '#375\|#365\|#212\|#258') | $said" \
     "^1 \| Would remove from #81's lists: #212, #258, #365, #375$" \
     "garden dev roadmap prune removes every list item whose leading tickets or PRs are all closed, in Your next actions, Ready for master, Open pull requests, Open tickets by kind and Claude: working on now"

like "$(printf '%s' "$body" | grep -c '#340 (open; mentions ~~#337~~ further on)')" "^1$" \
     "An item's leading tickets are the ones it starts with, before its first ( or :; one that only mentions a closed ticket further on stays"

like "$(printf '%s' "$body" | grep -c '(the test)') | $(printf '%s' "$body" | grep -c '^1\. \*\*#376\*\*') | $(printf '%s' "$body" | grep -A2 '^\*\*Planning model\*\*$' | tail -1)" \
     "^0 \| 1 \| - \(none open\)$" \
     "An item that is removed takes its sub-items with it; numbered lists are renumbered; a heading left with nothing under it says (none open)"

like "$(printf '%s' "$body" | grep -c -- '- ~~#330~~ merged\|(#300, in prose)\|~~#375~~ in an untouched section')" "^3$" \
     "Done since, the prose at the top of each section, and every section not named above are left alone"

unchanged=$(g dev roadmap --body "$tmp/roadmap.md" prune --closed 365 --dry-run)
like "$unchanged | $(printf '%s' "$body" | head -1)" "^Would remove from #81's lists: #365 \| <a id=\"merges\"></a>$" \
     "--dry-run says what would go and changes nothing; --body FILE --closed N,N does it offline, for tests"

workflow="$code/.github/workflows/roadmap.yml"
like "$(tr '\n' ' ' < "$workflow")" "push:.*branches: \[master, cli_client, desktop_client, phone_client, add_seed\].*schedule:.*garden dev roadmap prune.*garden dev roadmap strike" \
     "The roadmap workflow runs it whenever a ticket or PR closes, on every push to master and the client branches, and once a day, before strike"

like "$(tr '\n' ' ' < "$code/.claude/CLAUDE.md")" "Removed when done, struck elsewhere.*garden dev roadmap prune" \
     ".claude/CLAUDE.md says merged and closed items are removed by the tool, not by hand"
