#!/usr/bin/env bash
# Acceptance for #224: a different program called `garden` (Garden.io's, the Rust git tool, Debian's game) may come
# first on PATH. The install page checks for one before and after installing, docs/app/different_garden_installed.md
# says what to do, and `garden doctor` names it, without ever running it. Installs a copy of the code into a
# throwaway virtualenv, offline (as 0220_package_name.t does); never your own environment, checkout or PATH.
#   prove tests/acceptance/0224_different_garden.t      or   bash tests/acceptance/0224_different_garden.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3
code=$(cd "$here/../.." && pwd)
page="$code/docs/app/different_garden_installed.md"

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" PIP_DISABLE_PIP_VERSION_CHECK=1
unset GARDEN_HOME PYTHONPATH VIRTUAL_ENV

plan 9

# ---------------------------------------------------------------- the page, and the install page's two checks
links=$(cd "$code" && grep -c 'different_garden_installed.md' README.md docs/app/getting_started.md docs/app/install.md docs/app/README.md docs/INDEX.md | tr '\n' ' ')
like "$([ -f "$page" ] && echo page) $links" "^page README.md:1 docs/app/getting_started.md:1 docs/app/install.md:3 docs/app/README.md:1 docs/INDEX.md:1 $" \
     "docs/app/different_garden_installed.md exists, linked from the README's contents, getting_started.md, install.md (before and after the steps, and at the postal-code tables) and the docs indexes"
runs=$(sed -n '/^```/,/^```/p' "$page" | grep -v '^#\|^```' | grep -E '^ *garden( |$)' | grep -v '^ *garden doctor' | wc -l)
like "$(grep -c 'type -a garden' "$code/docs/app/install.md") $runs" "^2 0$" \
     "install.md checks with type -a garden before and after installing; the page's recipes never run an unknown garden"

# ---------------------------------------------------------------- doctor, with a real install and a different garden
src="$tmp/src"
mkdir -p "$src" && (cd "$code" && tar cf - --exclude=.git --exclude=build --exclude='*.egg-info' --exclude=__pycache__ \
    --exclude=data/local --exclude=data/zones garden data pyproject.toml README.md LICENSE) | (cd "$src" && tar xf -)
venv="$tmp/venv"
if ! { "$python" -m venv --system-site-packages "$venv" && (cd "$src" && "$venv/bin/pip" install -q --no-deps --no-build-isolation -e .); } >"$tmp/pip.log" 2>&1; then
    for n in 1 2 3 4 5 6 7; do skip "could not make a virtualenv and pip install -e . here: $(tail -1 "$tmp/pip.log")"; done; exit 0
fi
other="$tmp/.garden/bin/garden"                          # where Garden.io's installer puts its garden
mkdir -p "$(dirname "$other")"
printf '#!/bin/sh\necho "not garden-plan"; touch "%s/the-other-garden-ran"\n' "$tmp" > "$other" && chmod +x "$other"
base=/usr/bin:/bin

# ---------------------------------------------------------------- a wide berth (#220 Q2): garden is left to the other
berth=$(cd "$tmp" && PATH="$venv/bin:$tmp/.local/bin:$tmp/.garden/bin:$base" "$venv/bin/garden" doctor --quick 2>&1 | grep 'the garden command')
like "$berth" "ok +the garden command: .garden. is left to another program, $other \\(Garden.io's DevOps command\\); this garden answers to .garden-plan." \
     "with someone else's garden installed, garden doctor leaves garden to it (ok), and this garden answers to garden-plan"
if [ -w /usr/local/bin ]; then
    skip "running as root: garden doctor --fix-link would link in /usr/local/bin, outside this test's HOME"
else
    (cd "$tmp" && PATH="$venv/bin:$tmp/.local/bin:$tmp/.garden/bin:$base" "$venv/bin/garden" doctor --fix-link --quick >/dev/null 2>&1)
    is "$(ls "$tmp/.local/bin" 2>&1 | tr '\n' ' ')" "garden-plan " \
       "garden doctor --fix-link then links only garden-plan into ~/.local/bin, never a garden of its own"
fi
functions=$(cd "$tmp" && PATH="$venv/bin:$tmp/.garden/bin:$base" bash -c 'eval "$(garden-plan gardens shell-init)"; echo "$(type -t garden-plan) $(type -t garden)"')
is "$functions" "function file" \
   "garden-plan gardens shell-init defines a garden-plan shell function, and leaves the other program's garden alone"

rm -rf "$tmp/.local/bin"
mkdir -p "$tmp/.local/bin" && ln -s "$venv/bin/garden" "$tmp/.local/bin/garden"   # a garden link of ours, from before the other arrived
ours_first=$(cd "$tmp" && PATH="$venv/bin:$tmp/.local/bin:$tmp/.garden/bin:$base" "$venv/bin/garden" doctor --quick 2>&1 | grep 'the garden command')
like "$ours_first" "ok +the garden command: \`garden\` on your PATH runs this program \($venv/bin/garden\)" \
     "garden doctor is ok when the first garden on PATH is this program, and names it"
unlike "$ours_first" "different program" "(a different garden after this one's link is fine)"

other_first=$(cd "$tmp" && PATH="$venv/bin:$tmp/.garden/bin:$tmp/.local/bin:$base" "$venv/bin/garden" doctor --quick 2>&1 | tr '\n' ' ')
like "$other_first" "WARN +the garden command: in a new terminal \(without this virtualenv\), \`garden\` is a different program, not this program: $other \(Garden.io's DevOps command\) +-> see docs/app/different_garden_installed.md; meanwhile \`garden-plan\` always runs this one" \
     "garden doctor WARNs when a different garden comes first on PATH, naming it and pointing to the page and to garden-plan"
is "$([ -e "$tmp/the-other-garden-ran" ] && echo ran || echo "never run"); $(PATH="$tmp/.garden/bin:$venv/bin:$base" garden-plan --version | cut -d' ' -f1)" \
   "never run; garden" "it never runs that program, and garden-plan works whichever garden comes first"
