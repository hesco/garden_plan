#!/usr/bin/env bash
# Acceptance for #167: `garden save --init-local` asks for your name and email when git has none, keeps them in the
# plan repository's own config, and never fails for want of them.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) in a throwaway HOME with no git identity;
# never your own garden or your ~/.gitconfig.
#   prove tests/acceptance/0167_save_identity.t      or   bash tests/acceptance/0167_save_identity.t
# The terminal checks type into `script` (util-linux), which gives garden a terminal; they skip without it.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
command -v git >/dev/null || { echo "1..0 # SKIP git is not installed"; exit 0; }
GARDEN=$(command -v "$GARDEN")

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" GIT_CONFIG_NOSYSTEM=1
unset GIT_CONFIG_GLOBAL                  # a git setting outside HOME would let your own identity in
unset GARDEN_HOME GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL EMAIL
g() { "$GARDEN" "$@" 2>&1; }
new_garden() { g init "$tmp/$1" --non-interactive --no-default --no-link --year 2027 >/dev/null; cd "$tmp/$1" || exit 1; }
author() { git -C "$1" log -1 --format='%an <%ae>' 2>&1; }

plan 17

# At a terminal: garden asks, and the commit is by what was typed (#167 Q1: then asks where, default global).
at_a_terminal() {   # the three answers, typed a moment apart
    (sleep 3; printf '%s\n' "$1"; sleep 1; printf '%s\n' "$2"; sleep 1; printf '%s\n' "$3") \
        | EMAIL=gardener@example.org script -qec "'$GARDEN' save --init-local" /dev/null 2>&1 | tr -d '\r'
}
new_garden typed
if command -v script >/dev/null; then
    typed=$(at_a_terminal 'Ada Lovelace' 'ada@example.org' '')
    like "$(printf '%s' "$typed" | tr '\n' ' ')" \
         "Name of gardener credited for changes to garden plan \[.+\]: .*Email of gardener credited for changes to garden plan \[gardener@example\.org\]: " \
         "at a terminal, save --init-local asks for the gardener's name and email, \$USER and \$EMAIL suggested"
    is "$(author data/local)" "Ada Lovelace <ada@example.org>" "and the first commit is by what was typed"
    like "$typed" "only for this one garden, or globally for all git repos on this machine \(garden/global\) \[global\]" \
         "then it asks: this garden only, or globally for every repository (default global)"
    is "$(git config --global user.email; git -C data/local config --local user.email || echo none-local)" "ada@example.org
none-local" "Enter (global) puts them in ~/.gitconfig, not the garden's repository"
    like "$typed" "git config --global user.name \"Your Name\"" "and says how to change them, as a command that works"
    rm -f "$HOME/.gitconfig"

    new_garden typed_here
    at_a_terminal 'Grace Hopper' 'grace@example.org' 'garden' >/dev/null
    is "$(git -C data/local config --local user.email; git config --global user.email || echo none-global)" "grace@example.org
none-global" "'garden' puts them in data/local/.git/config only"
else
    for check in 1 2 3 4 5 6; do skip "no 'script' command to give garden a terminal"; done
fi

# Without a terminal: defaults, a reminder, and the commit goes through.
new_garden quiet
quiet=$(g save --init-local </dev/null)
like "$quiet" "Committed your plan in" "without a terminal it still commits; it never fails for want of an identity"
like "$(author data/local)" "^.+ <$(id -un)@.+>$" "with the defaults: the account's name or login, and login@hostname"
like "$quiet" "config user\.name \"Your Name\"" "and it prints how to change them"
is "$(git -C data/local config --local user.email | sed 's/@.*/@…/')" "$(id -un)@…" "nobody agreed to a global change, so they go into the garden's repository"
ok "$([ -e "$HOME/.gitconfig" ] && echo 1 || echo 0)" "~/.gitconfig is not created or changed"

# A later save asks nothing: change the plan, save again.
python3 -c "import sqlite3; c = sqlite3.connect('data/local/garden.sqlite'); c.execute(\"UPDATE settings SET a = 'Settings (edited)' WHERE line = 1\"); c.commit()"
later=$(g save </dev/null)
like "$later" "Committed your plan in" "a later garden save commits the change"
unlike "$later" "Name of gardener|To change that" "and asks nothing"

# Already set (here, globally): nothing asked, nothing written.
new_garden known
git config --global user.name "Known Gardener"; git config --global user.email known@example.org
known=$(g save --init-local </dev/null)
unlike "$known" "Name of gardener|To change that" "when git already has a name and email, garden asks nothing"
is "$(git -C data/local config --local user.name; author data/local)" "Known Gardener <known@example.org>" \
   "and writes nothing to the repository's config: the commit uses git's own settings"
rm -f "$HOME/.gitconfig"

# The shared-data commit: data/ inside a repository with no identity (a contributor's checkout).
new_garden shared
git init -q . && printf 'data/local/\n' > .gitignore
shared=$(g save </dev/null)
like "$shared" "Committed shared data in" "the shared-data commit in the repository that holds data/ goes through too"
like "$(author .)" "^.+ <$(id -un)@.+>$" "with the same defaults, kept in that repository's own config"
