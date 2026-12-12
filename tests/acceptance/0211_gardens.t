#!/usr/bin/env bash
# Acceptance for #211: several gardens per grower. The folder design (Q6, for the alpha): gardens live one
# folder each in Documents/garden_plans, named for the URL-safe form of the garden's name, which garden.toml keeps
# as written (Q1); then the `garden gardens` commands (Q2), a garden opened per shell (Q3).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0211_gardens.t      or   bash tests/acceptance/0211_gardens.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" XDG_DOCUMENTS_DIR="$tmp/Documents"
unset GARDEN_HOME
g() { (cd "$tmp" && "$GARDEN" "$@" 2>&1); }
gardens="$tmp/Documents/garden_plans"

plan 21

made=$(g init backyard --non-interactive --no-link)
like "$made" "Creating a garden in $gardens/backyard" "garden init backyard makes Documents/garden_plans/backyard (the platform's gardens folder)"
like "$(g init "Mom's yard" --non-interactive --no-link --no-default)" "Creating \"Mom's yard\" in $gardens/moms_yard" \
     "a garden's name becomes a URL-safe folder name: \"Mom's yard\" -> moms_yard (Q1)"
like "$(cat "$gardens/moms_yard/garden.toml")" "name = \"Mom's yard\"" "and garden.toml keeps the name as written (garden.name)"
is "$(g config paths gardens 2>/dev/null)" "$gardens" "garden config paths gardens prints the gardens folder (#208)"
like "$(g init "$tmp/elsewhere/plot" --name "East plot" --non-interactive --no-link --no-default)" "Creating \"East plot\" in $tmp/elsewhere/plot" \
     "a folder instead of a name puts the garden there, with --name for its name"

# ---------------------------------------------------------------- garden gardens (Q2), opened per shell (Q3)
listed=$(g gardens list)
like "$(printf '%s' "$listed" | tr '\n' ' ')" "backyard +$gardens/backyard +\(zone 6b, default\) +moms_yard +$gardens/moms_yard +\(\"Mom's yard\", zone 6b\)" \
     "garden gardens list shows your gardens, marking the default, with each one's zone"
is "$(g gardens list --json | "$python" -c 'import json, sys; print(" ".join(g["name"] for g in json.load(sys.stdin)))')" \
   "backyard moms_yard east_plot" "(and as JSON: every garden made is in the list)"

opened=$(cd /tmp && PATH="$(dirname "$GARDEN"):$PATH" bash -c 'PS1="\$ "; eval "$(garden gardens shell-init)"
    garden gardens open moms_yard >/dev/null; printf "%s|" "$(eval echo "\"$PS1\"")"; garden gardens which 2>&1 | tr "\n" " "
    printf "|"; garden gardens list | grep "^\*"; garden gardens close >/dev/null; printf "|%s" "${GARDEN_OPEN:-closed}"' 2>&1)
like "$opened" "^\(garden:moms_yard\) \\\$ \|moms_yard \(\"Mom's yard\"\) +$gardens/moms_yard +chosen by: open in this shell" \
     "garden gardens open NAME, in this shell only (GARDEN_OPEN, and the prompt), works on that garden outside its folder"
like "$(printf '%s' "$opened" | tr '\n' ' ')" "\|\* moms_yard .* \|closed$" "(the list marks it open with *; garden gardens close closes it)"
like "$(cd "$gardens/backyard" && GARDEN_OPEN="$gardens/moms_yard" "$GARDEN" gardens which 2>&1 | tr '\n' ' ')" \
     "^backyard +$gardens/backyard +chosen by: garden.toml in $gardens/backyard" \
     "inside another garden's folder, or with --data-dir or GARDEN_HOME, that garden is used instead"
missing=$(g gardens open nope; echo "exit $?")
like "$(printf '%s' "$missing" | tr '\n' ' ')" "no garden called 'nope'\. Your gardens: backyard, east_plot, moms_yard\. Next: \`garden gardens init nope\` makes it.* exit 1" \
     "garden gardens open NAME for a garden not in the list says which ones are, and how to make one (rule 9)"
is "$(cd "$tmp" && "$python" -c 'from garden import gardens; print(sorted(g["name"] for g in gardens.all_gardens()))' 2>&1)" "['backyard', 'east_plot', 'moms_yard']" \
   "the list and the open garden are an importable function's data (garden.gardens), for the GUI and the API (#25, #101, #103)"

mkdir -p "$tmp/old" && cp "$gardens/backyard/garden.toml" "$tmp/old/" && sed -i '/^name = /d' "$tmp/old/garden.toml"
like "$(g gardens add "$tmp/old" --name "Old plot") $(g gardens rename old_plot "Older plot") $(g -y gardens forget older_plot) $(ls "$tmp/old")" \
     "old_plot is in your gardens.*renamed \"Older plot\"; in your list as older_plot.*older_plot is out of your list; its folder is untouched.* garden\\.toml$" \
     "garden gardens add, rename and forget: a garden you already have into the list, a new name, out again (its folder stays)"

by_hand=$(cd /tmp && PATH="$(dirname "$GARDEN"):$PATH" bash -c 'PS1="\$ "; eval "$(garden gardens open backyard --shell)"; eval echo "\"$PS1\""' 2>&1)
like "$by_hand" "^\(garden:backyard\) \\\$ ?$" "opened by hand (eval \"\$(garden gardens open NAME --shell)\"), the prompt shows it too"
echo 'eval "$(garden gardens shell-init)"' >> "$HOME/.bashrc"
like "$(g gardens open backyard | tr '\n' ' ')" "Your ~/\.bashrc sets up \`garden gardens open\`, but this shell started before it was added\. Run: +source ~/\.bashrc" \
     "in a shell started before ~/.bashrc had shell-init, garden gardens open says to source it"

followed=$(cd /tmp && PATH="$(dirname "$GARDEN"):$PATH" bash -c 'PS1="\$ "; eval "$(garden gardens shell-init)"
    garden gardens open moms_yard >/dev/null; p() { eval echo "\"$PS1\""; }
    cd "$1/backyard/data"; p; cd /; p' _ "$gardens" 2>&1 | tr '\n' '|')
is "$followed" "(garden:backyard) \$ |(garden:moms_yard) \$ |" \
   "the prompt follows cd: inside another garden's folder it names that garden (which is the one used), outside it the open one"

mixed=$(cd /tmp && PATH="$(dirname "$GARDEN"):$PATH" bash -c 'PS1="\$ "; eval "$(garden gardens shell-init)"
    eval "$(garden gardens open backyard --shell)" && printf "%s|" "$GARDEN_OPEN_NAME"
    garden gardens open moms_yard --default | head -c 40' 2>&1 | tr '\n' ' ')
like "$mixed" "^backyard\|ok +moms_yard is your default garden" \
     "with the shell function loaded, open --shell (by hand) and open --default still work: the function passes them through"

like "$(cd "$gardens/backyard" && GARDEN_OPEN="$gardens/moms_yard" "$GARDEN" gardens list 2>&1 | tail -1)" \
     "^\(\* open in this shell; here, inside backyard's folder, commands use backyard; " \
     "inside another garden's folder, the list's footnote says that garden is the one used there (as the prompt does)"

rcfile="$tmp/rc-test/.bashrc"; mkdir -p "$tmp/rc-test"
installed=$(HOME="$tmp/rc-test" SHELL=/bin/bash "$GARDEN" gardens shell-init --install </dev/null 2>&1; echo "exit $?"
            HOME="$tmp/rc-test" SHELL=/bin/bash "$GARDEN" -y gardens shell-init --install 2>&1
            HOME="$tmp/rc-test" SHELL=/bin/bash "$GARDEN" -y gardens shell-init --install 2>&1; grep -c 'garden gardens shell-init' "$rcfile")
like "$(printf '%s' "$installed" | tr '\n' ' ')" "pass --yes.* exit 3 ok +added to $rcfile.* ok +$rcfile already has it.* 1$" \
     "garden gardens shell-init --install asks first, adds the line to ~/.bashrc once, and says when it's already there"
mkdir -p "$tmp/rc-eval"
loaded=$(cd /tmp && HOME="$tmp/rc-eval" SHELL=/bin/bash PATH="$(dirname "$GARDEN"):$PATH" bash -c 'PS1="\$ "
    eval "$(garden -y gardens shell-init --install)"
    garden gardens open backyard >/dev/null; printf "%s|" "$(eval echo "\"$PS1\"")"; grep -c "garden gardens shell-init" ~/.bashrc' 2>&1)
like "$(printf '%s' "$loaded" | tr '\n' ' ')" "ok +added to $tmp/rc-eval/.bashrc\. Loaded in this shell too.* \(garden:backyard\) \\\$ \|1$" \
     "eval \"\$(garden gardens shell-init --install)\" adds the line and loads the function into the shell it runs in: no source ~/.bashrc"
like "$(cd "$tmp" && "$python" -c 'from garden import dev_try; print(dev_try.env_text("/t", 218, "/home/you", None))' | grep -n 'shell-init\|^export PATH' | tr '\n' ' ')" \
     "export PATH=.* [0-9]+:eval \"[$]\(garden gardens shell-init 2>/dev/null\)\"" \
     "a garden dev try shell has the function already, after the try's garden is first on PATH"
