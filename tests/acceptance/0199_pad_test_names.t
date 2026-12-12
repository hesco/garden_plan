#!/usr/bin/env bash
# Acceptance for #199: the acceptance tests are named NNNN_<topic>.t, the ticket's number padded with zeros to four
# digits, so they sort in ticket order. The rename is tests/pad_acceptance_names.py (git mv, then a scripted rewrite).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one); never your own garden.
#   prove tests/acceptance/0199_pad_test_names.t      or   bash tests/acceptance/0199_pad_test_names.t
# The suite's own count is checked by hand in the PR's recipe: `prove tests/acceptance/` passes with as many tests as
# before the rename, plus this file's.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)

plan 6

is "$(cd "$here" && ls *.t | grep -vE '^[0-9]{4}_[a-z0-9_]+\.t$' | tr '\n' ' ')" "" \
   "every ticket script in tests/acceptance/ is named NNNN_<topic>.t: four digits, padded with zeros"
is "$(cd "$here" && ls *.t | tr '\n' ' ')" "$(cd "$here" && ls *.t | sort -n | tr '\n' ' ')" \
   "ls tests/acceptance/*.t lists them in ticket-number order"
ok "$([ -f "$here/0214_site_reanchor.t" ] && [ ! -e "$here/site_reanchor.t" ] && echo 0 || echo 1)" \
   "site_reanchor.t has a ticket of its own (#214, made for it) and its number: 0214_site_reanchor.t"

old=$(cd "$code" && git grep -lE '(^|[^0-9A-Za-z_./])tests/acceptance/[0-9]{1,3}_[a-z0-9_]+\.t' -- \
      ':!docs/dev/development_history.md' ':!docs/dev/issues' ':!tests/pad_acceptance_names.py' ':!tests/acceptance/0199_pad_test_names.t' 2>/dev/null | tr '\n' ' ')
is "$old" "" "no tracked file outside the history names an old, unpadded script (tests/acceptance/1_text_store.t and the like)"

if git -C "$code" rev-parse --git-dir >/dev/null 2>&1; then
    like "$(git -C "$code" log --follow --format=%h -- tests/acceptance/0001_text_store.t | wc -l)" "^ *([2-9]|[1-9][0-9]+)$" \
         "git log --follow tests/acceptance/0001_text_store.t shows the file's history from before the rename"
else
    skip "not a git checkout: no history to follow"
fi

like "$(grep -h 'NNNN_<topic>\.t' "$code/.claude/CLAUDE.md" "$code/.github/pull_request_template.md" "$here/README.md" | wc -l)" "^ *[3-9]" \
     ".claude/CLAUDE.md, the PR template and tests/acceptance/README.md give the naming rule as NNNN_<topic>.t"
