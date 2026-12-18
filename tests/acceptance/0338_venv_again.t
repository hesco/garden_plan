#!/usr/bin/env bash
# #338: install.md says how to make .venv again: no mkdir, deactivate first.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
install="$code/docs/app/install.md"
contributing="$code/docs/CONTRIBUTING.md"
flat() { tr '\n' ' '; }

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT

plan 4

like "$(flat <"$install")" 'Making `.venv` again.*`python3 -m venv` makes the folder itself, so there is nothing to `mkdir`' \
     "install.md says that python3 -m venv makes .venv itself (no mkdir)"

like "$(sed -n '/Making `.venv` again/,/new terminal instead/p' "$install" | flat)" \
     'deactivate .* rm -rf \.venv .* repeat the steps above from `python3 -m venv`.*open a new terminal instead' \
     "It shows how to make .venv again: deactivate first (or a new terminal), then remove it and repeat the setup"

like "$(flat <"$contributing")" 'if not: `deactivate`, `rm -rf \.venv` and repeat the +setup; see "Making `\.venv` again"' \
     "CONTRIBUTING.md says the same where it tells you to rm -rf .venv"

# The ticket's case, for real: a .venv still active whose files are gone, then the page's steps. The shell
# has run its python3 once, so bash remembers that path (as yours had): that is what fails.
if ! python3 -m venv "$tmp/probe" >/dev/null 2>&1; then
    skip "python3 -m venv doesn't work here (sudo apt install python3-venv)"
else
    result=$(cd "$tmp" && bash -c '
        python3 -m venv .venv
        . .venv/bin/activate
        python3 -c pass
        rm -rf .venv
        python3 -m venv .venv 2>&1 | grep -o "No such file or directory" | head -1
        deactivate
        rm -rf .venv
        python3 -m venv .venv && . .venv/bin/activate && command -v python3
    ' 2>&1 | flat)
    like "$result" "^No such file or directory $tmp/\.venv/bin/python3 *$" \
         "With a broken .venv still active, the page's steps make a working one (the error first, then the fix)"
fi
