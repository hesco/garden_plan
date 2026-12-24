#!/usr/bin/env bash
# Acceptance for #447: recovery steps written down as we go; recipes never change a client branch.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0447_recovery.t      or   bash tests/acceptance/0447_recovery.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)
recovery="$code/docs/dev/recovery.md"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

plan 7

headings=$(grep -c "^\*\*What you see:\*\*\|^\*\*Why:\*\*\|^\*\*Recover\|^\*\*Avoid it:\*\*" "$recovery")
linked=$(grep -c "(recovery.md)" "$code/docs/dev/README.md")
ok $([ "$headings" -ge 24 ] && [ "$linked" -eq 1 ]; echo $?) \
   "docs/dev/recovery.md exists, linked from docs/dev/README.md, one entry per stumble: what you see, why, how to recover, how to clean up, how to avoid it"

missing=""
for stumble in "half-done merge\|merge stopped with conflicts" "stash during a merge" "can't sign in to GitHub" "adb connection" "try left behind" "branch a recipe made"; do
    grep -qi "^## .*\($stumble\)" "$recovery" || missing="$missing [$stumble]"
done
is "$missing" "" \
   "It starts with the stumbles already met (a half-done merge on a client branch, a stash during a merge, a try that can't sign in to GitHub, the phone's adb connection, a try left behind, a branch a recipe made)"

rule=$(tr '\n' ' ' < "$code/.claude/CLAUDE.md")
like "$rule" "docs/dev/recovery.md.*A recipe never changes .master., .cli_client., .desktop_client., .phone_client. or .add_seed." \
     "CLAUDE.md says: when @hesco asks for help with a stumble, the recovery goes into recovery.md in the same sitting (and the recipe that caused it is fixed); a recipe never merges, rebases or resets on a client branch"

printf 'On cli_client:\n\n```\ngit merge origin/master\n```\n' > "$tmp/steps.md"
printf '```\ngit checkout -b check-throw-me-away\ngit merge origin/master\ngit checkout cli_client\ngit branch -D check-throw-me-away\n```\n' > "$tmp/checks.md"
warned=$("$GARDEN" dev recipe 1 "$tmp/checks.md" --reproduce "$tmp/steps.md" --dry-run 2>&1 | grep "^WARN")
like "$warned" "^WARN line 4: .git merge origin/master. would change the branch you're on" \
     "garden dev recipe warns when a recipe's commands merge, rebase, reset or push without first making a branch of their own (git checkout -b or git switch -c), and names the line"

like "$(cat "$code/.github/pull_request_template.md")" "docs/dev/recovery.md" \
     "The PR template's clean-up step points to recovery.md"

recipe=$(cd "$code" && python3 -c 'from garden import dev_recipe; print(dev_recipe.recipe_section(7, "garden plant list"))')
comments=$(cd "$code" && python3 -c '
import sys
from garden import dev_recipe
print(sum(1 for _, command in dev_recipe.commands_in(sys.stdin.read()) if command.startswith("#")))' <<< "$recipe")
like "$comments $(echo "$recipe" | tr '\n' ' ')" '^0 .*Set up, then open the try shell: +``` garden dev try 7 ```' \
     "No comment inside a recipe's code blocks, and one command per block: what a command does is a line of text above its block"

serve_entry=$(grep -c '^## garden serve in a try shell: "No database at …/code/data/local/garden.sqlite"$' "$code/docs/dev/recovery.md")
like "$serve_entry $(sed -n '/^## garden serve in a try shell/,/^## The phone/p' "$code/docs/dev/recovery.md" | tr '\n' ' ')" \
     '^1 .*\*\*Why:\*\* garden finds your garden from the folder you.re in.*cd "\$GARDEN_TRY_FOLDER/garden".*garden dev try --clean.*#525.*#528' \
     "recovery.md says why garden serve in a try shell answers with a traceback (started outside the try garden), the way back, and the fixes on their way (@hesco, in chat, 2026-12-23 20:18: \"are those tracebacks, the need to invoke the local server from correct context and how to recover documented in the docs/ ???\")"

