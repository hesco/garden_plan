#!/usr/bin/env bash
# #317: "GitHub needs a sign-in" says how to recover, in a try shell and out of one.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp/try_home" XDG_CONFIG_HOME="$tmp/try_home/.config" XDG_CACHE_HOME="$tmp/try_home/.cache"
# run from inside a try shell too: none of that try's own settings may leak into these
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME GITHUB_TOKEN GH_TOKEN GH_CONFIG_DIR GARDEN_TRY_PR GIT_CONFIG_GLOBAL
unset GARDEN_TRY_FOLDER GARDEN_TRY_REAL_HOME GARDEN_TRY_YOUR_VENV
mkdir -p "$HOME" "$tmp/real_home"
echo "the checks" > "$tmp/checks.md"

# any command that needs GitHub; --dry-run still reads the PR's description
# GH_CONFIG_DIR names an empty folder, so no gh sign-in can be found: not even through a try's gh-auth, when
# this runs inside a granted try shell.
needs_github() {
    (cd "$tmp" && GH_CONFIG_DIR="$tmp/no_gh_settings" "$GARDEN" dev recipe 1 "$tmp/checks.md" --dry-run 2>&1 </dev/null)
}

# as in a try shell made from a real home at $tmp/real_home
in_a_try() {
    GARDEN_TRY_PR=236 GIT_CONFIG_GLOBAL="$tmp/real_home/.gitconfig" needs_github
}

plan 13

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

# garden dev gh-auth (#317 Q1): a try shell as `garden dev try` makes it, driven through bash at its prompts.
code=$(cd "$here/../.." && pwd)
try_folder="$tmp/garden-try-317-x"
real_gh="$tmp/real_home/.config/gh"
mkdir -p "$try_folder/home"
(cd "$code" && python3 -c "
from garden import dev_try
open('$try_folder/env', 'w').write(dev_try.env_text('$try_folder', 317, '$tmp/real_home', ''))")

# each line runs at its own prompt; GH_CONFIG_DIR is printed as the next prompt sees it
in_try_shell() {
    printf '%s\n' "$@" | HOME="$tmp/try_home" GARDEN_TRY_REAL_HOME="$tmp/real_home" \
        bash --rcfile "$try_folder/env" -i 2>/dev/null | grep -v "^ok 1\|^not ok 1"
}

started=$(in_try_shell 'echo "gh: [${GH_CONFIG_DIR:-none}]"')
is "$started" "gh: [none]" "A try shell starts without your gh sign-in (Q1)"

granted=$(in_try_shell "$GARDEN dev gh-auth" 'echo "gh: [${GH_CONFIG_DIR:-none}]"')
like "$granted" "gh: \[$real_gh\]" \
     "garden dev gh-auth, in a try shell, makes gh use your sign-in (GH_CONFIG_DIR set to your real ~/.config/gh) from the next prompt"

kept=$(in_try_shell 'echo "gh: [${GH_CONFIG_DIR:-none}]"')
is "$kept" "gh: [$real_gh]" "It sticks: re-entering the try keeps it"

status=$(in_try_shell "$GARDEN dev gh-auth status")
revoked=$(in_try_shell "$GARDEN dev gh-auth revoke" 'echo "gh: [${GH_CONFIG_DIR:-none}]"')
like "$(printf '%s %s' "$status" "$revoked" | tr '\n' ' ')" "uses: $real_gh.*Revoked.*gh: \[none\]" \
     "garden dev gh-auth revoke turns it off from the next prompt; garden dev gh-auth status says which is in effect"

by_hand=$(in_try_shell "export GH_CONFIG_DIR=\"$real_gh\"" 'echo "gh: [${GH_CONFIG_DIR:-none}]"' 'echo "gh: [${GH_CONFIG_DIR:-none}]"')
is "$(printf '%s' "$by_hand" | tr '\n' ' ')" "gh: [$real_gh] gh: [$real_gh]" \
   "A GH_CONFIG_DIR you export yourself stays from prompt to prompt, as the sign-in help says, even in a try of a PR with no gh-auth"

started_inside=$(GH_CONFIG_DIR="$real_gh" in_try_shell 'echo "gh: [${GH_CONFIG_DIR:-none}]"')
is "$started_inside" "gh: [none]" "A try shell opened from a shell that had GH_CONFIG_DIR still starts without your sign-in (Q1)"

no_sign_in=$(in_try_shell "$GARDEN dev gh-auth")
like "$no_sign_in" "no gh sign-in in $real_gh yet: run gh auth login in your own shell" \
     "With no gh sign-in in your real home, it says so, and to run gh auth login in your own shell"
in_try_shell "$GARDEN dev gh-auth revoke" >/dev/null

outside=$("$GARDEN" dev gh-auth 2>&1)
like "$outside" "already uses your gh sign-in" "Outside a try shell, it says your own shell already uses your sign-in, and changes nothing"

grep -v garden_try_gh_auth "$try_folder/env" > "$try_folder/env.old"
mv "$try_folder/env.old" "$try_folder/env"
mkdir -p "$try_folder/venv/bin" "$tmp/fake_bin"
printf '#!/bin/sh\necho "real gh sees: [${GH_CONFIG_DIR:-none}]"\n' > "$tmp/fake_bin/gh"
chmod +x "$tmp/fake_bin/gh"
old_try=$(PATH="$try_folder/venv/bin:$tmp/fake_bin:$PATH" GARDEN_TRY_FOLDER="$try_folder" \
          GARDEN_TRY_REAL_HOME="$tmp/real_home" "$GARDEN" dev gh-auth 2>&1)
called=$(PATH="$try_folder/venv/bin:$tmp/fake_bin:$PATH" gh auth status)
like "$(printf '%s %s' "$old_try" "$called" | tr '\n' ' ')" "now uses your sign-in.*real gh sees: \\[$real_gh\\]" \
     "In a try made before this (or by a garden without gh-auth), gh uses your sign-in at once, through a gh stand-in in the try's venv"
