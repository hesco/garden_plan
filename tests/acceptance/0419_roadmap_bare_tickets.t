#!/usr/bin/env bash
# Acceptance for #419: a ticket with no pull request and no open question leaves @hesco's list for Claude's queue.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0419_roadmap_bare_tickets.t      or   bash tests/acceptance/0419_roadmap_bare_tickets.t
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
<a id="next"></a>

## Your next actions

### Infrastructure

1. **#416** (#415: a pull request to review).
2. **Merge `cli_client` into master** when it has settled.
3. **#500** (yours): read the published science.
4. **#501** (a ticket with an open question).

### desktop_client: the API and the desktop application

1. **Curate photos for the shipped varieties (#364)**: its questions are answered.
   - start with the sample gardens' crops

<a id="claude"></a>

## Claude: working on now

**desktop_client: the week (#366)**

- #101 (the JSON API)

---

<a id="story"></a>
EOF2

plan 7

result=$(g dev roadmap --body "$tmp/roadmap.md" prune --closed "" --prs 416 --questions 501)
next_actions=$(printf '%s\n' "$result" | sed -n '/id="next"/,/id="claude"/p')
claude_queue=$(printf '%s\n' "$result" | sed -n '/id="claude"/,/id="story"/p')

unlike "$next_actions" "#364" \
       "garden dev roadmap prune moves an item of Your next actions that leads with an open ticket (not a pull request) and no open Questions on Design to Claude: working on now, under the same branch heading"
like "$(printf '%s' "$claude_queue" | tr '\n' '|')" "desktop_client: the week.*#101.*Curate photos for the shipped varieties \(#364\).*sample gardens" \
     "... under the same branch heading, with its sub-items"

like "$result" "#364 moved to Claude's queue: no pull request, no open question" \
     "It says so: \"#364 moved to Claude's queue: no pull request, no open question\""

like "$(printf '%s' "$next_actions" | tr '\n' '|')" "#416.*#501" \
     "An item that leads with an open pull request, or with a ticket that has an open question (one under Waiting on you), stays"

like "$next_actions" "Merge .cli_client. into master" \
     "An item that leads with no ticket number stays (merge a branch, answer the questions, read the published science)"

like "$next_actions" "#500\*\* \(yours\)" "An item marked (yours) stays, for the rare work that is @hesco's with no PR"

like "$(tr -s ' \n' '  ' < "$code/.claude/CLAUDE.md")" "only pull requests, open questions and @hesco's own steps lead" \
     ".claude/CLAUDE.md says only pull requests, open questions and @hesco's own steps lead his list"

# --body FILE with --prs N,N and --questions N,N is how every check above runs: offline.
