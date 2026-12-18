#!/usr/bin/env bash
# #317: "GitHub needs a sign-in" says how to recover, in a try shell and out of one.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp/try_home" XDG_CONFIG_HOME="$tmp/try_home/.config" XDG_CACHE_HOME="$tmp/try_home/.cache"
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME GITHUB_TOKEN GH_TOKEN GH_CONFIG_DIR GARDEN_TRY_PR GIT_CONFIG_GLOBAL
mkdir -p "$HOME" "$tmp/real_home"
echo "the checks" > "$tmp/checks.md"

# any command that needs GitHub; --dry-run still reads the PR's description
needs_github() {
    (cd "$tmp" && "$GARDEN" dev recipe 1 "$tmp/checks.md" --dry-run 2>&1 </dev/null)
}

# as in a try shell made from a real home at $tmp/real_home
in_a_try() {
    GARDEN_TRY_PR=236 GIT_CONFIG_GLOBAL="$tmp/real_home/.gitconfig" needs_github
}

plan 4

without_your_sign_in=$(in_a_try)
mkdir -p "$tmp/real_home/.config/gh"
with_your_sign_in=$(in_a_try)
outside=$(needs_github)

like "$with_your_sign_in" "export GH_CONFIG_DIR=\"$tmp/real_home/.config/gh\"" \
     "In a try shell, with a gh sign-in in your real home, the message gives the line that uses it, with the path filled in"

like "$(printf '%s' "$without_your_sign_in" | tr '\n' ' ')" "Sign in from your own shell instead \(exit first\): gh auth login" \
     "In a try shell without one, it says to run gh auth login in your own shell, not the try"

like "$(printf '%s\n%s' "$outside" "$with_your_sign_in" | grep -c 'read -rs GITHUB_TOKEN')" "^2$" \
     "Everywhere, it says how to use a token instead, read in with read -rs GITHUB_TOKEN and exported"

unlike "$outside" "try" \
       "Outside a try shell, it says nothing about tries"
