#!/usr/bin/env bash
# Acceptance for #235: the roadmap (#81) kept current: closed tickets and PRs struck through, finished audits archived
# onto audit tickets. One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
# Offline, on a saved copy (--body); the checks that read GitHub run with GARDEN_TEST_NETWORK=1, and only read.
# Not checked here, by hand (they change GitHub): the workflow running when a ticket closes, and a real archive
# making its ticket. #235's recipe shows both.
#   prove tests/acceptance/0235_roadmap.t      or   bash tests/acceptance/0235_roadmap.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN
g() { (cd "$tmp" && "$GARDEN" "$@" 2>&1 </dev/null); }

cat > "$tmp/roadmap.md" <<'EOF'
## ▶ Your next task

- #232 (short codes, #229): ready for review.
1. ~~#228~~: merged.

## 🗂️ Open tickets by kind (audit, 2026-12-12)

**Records and the garden log**
- #154 (part 1 merged: #228)

## Later

- #183 (see `garden find #232`, and https://github.com/hesco/garden_plan/issues/232#issuecomment-1)
EOF

plan 9

struck=$(g dev roadmap --body "$tmp/roadmap.md" strike --closed 232,228)
like "$(printf '%s' "$struck" | grep -c '~~#232~~') $(printf '%s' "$struck" | grep -c '#154 (part 1 merged: ~~#228~~)') | $(printf '%s' "$struck" | grep -c '#229)\|`garden find #232`\|issues/232#issuecomment\|^1\. ~~#228~~: merged')" \
     "^1 1 \| 3$" \
     "garden dev roadmap strike strikes through every #N on #81 whose ticket or PR is closed, and leaves the rest alone: open ones, ones already struck, and #N inside code or a link's address"

printf '%s' "$struck" > "$tmp/once.md"
is "$(g dev roadmap --body "$tmp/once.md" strike --closed 232,228 | diff - "$tmp/once.md" && echo same)" "same" \
   "Running it twice changes nothing the second time"

if [ -n "$GARDEN_TEST_NETWORK" ]; then
    before=$(cd "$tmp" && gh api repos/hesco/garden_plan/issues/81 --jq .updated_at 2>/dev/null)
    said=$(g dev roadmap strike --dry-run)
    after=$(cd "$tmp" && gh api repos/hesco/garden_plan/issues/81 --jq .updated_at 2>/dev/null)
    like "$said | $([ "$before" = "$after" ] && echo unchanged)" "^(Would strike on #81: #[0-9]|Nothing to strike).* \| unchanged$" \
         "--dry-run shows what would change, and changes nothing"
else
    skip "--dry-run shows what would change, and changes nothing (reads GitHub: GARDEN_TEST_NETWORK=1)"
fi

like "$(printf '%s' "$struck" | head -3 | tail -1)" "^- ~~#232~~ \(short codes, #229\)" \
     "--body FILE --closed N,N does the same offline, on a saved copy, for tests"

workflow="$code/.github/workflows/roadmap.yml"
like "$(tr '\n' ' ' < "$workflow" 2>/dev/null)" "issues:.*closed.*push:.*branches: \[master, cli_client, desktop_client\].*schedule:.*issues: write.*garden dev roadmap strike" \
     "When a ticket or PR closes, a GitHub Actions workflow runs garden dev roadmap strike, so the roadmap follows without anyone running it"

# #319: GitHub blocks pull_request_target in public repositories (since 2026-12-02), so a merge is caught as a push
unlike "$(grep -v '^ *#' "$workflow")" "pull_request_target" \
       "The roadmap workflow doesn't use pull_request_target (#319)"
# By hand: close a ticket the roadmap mentions; the workflow's run (Actions tab) strikes it on #81 within a minute.

archived=$(g dev roadmap --body "$tmp/roadmap.md" archive "Open tickets" --number 236)
like "$(printf '%s' "$archived" | tr '\n' ' ') | $(printf '%s' "$archived" | grep -c '#154')" \
     "Your next task.*\*\*🗂️ Open tickets by kind \(audit, 2026-12-12\)\*\*: archived to #236 on [0-9-]+\. +## Later .* \| 0$" \
     "garden dev roadmap archive \"HEADING\" moves that section of #81 to a new audit ticket (labeled roadmap, closed, the section as it was); the section on #81 becomes one line pointing to it"
# By hand: `garden dev roadmap archive HEADING` for real makes the ticket; see #235's recipe.

like "$(g dev roadmap --body "$tmp/roadmap.md" archive "Open tickets" --to 142)" "archived to #142 on " \
     "--to N archives into an existing ticket as a comment, instead of a new ticket"

like "$(tr '\n' ' ' < "$code/.claude/CLAUDE.md")" "responses are complete and @hesco says so, .garden dev roadmap archive" \
     ".claude/CLAUDE.md says when to archive: when an audit's responses are complete, and @hesco says so"
