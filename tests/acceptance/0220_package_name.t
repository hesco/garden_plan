#!/usr/bin/env bash
# Acceptance for #220: the package is named garden-plan (on PyPI, in Debian, in pip's records); the command stays
# `garden`, with `garden-plan` as a second name for it. Installs a copy of the code into a throwaway virtualenv,
# offline (--no-deps --no-build-isolation); never your own environment or checkout. An install made before the
# rename (found under the old name) is checked by tests/unit/test_version_name.py.
#   prove tests/acceptance/0220_package_name.t      or   bash tests/acceptance/0220_package_name.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" PIP_DISABLE_PIP_VERSION_CHECK=1
unset GARDEN_HOME PYTHONPATH

plan 5

# A copy of the code to install from: pip writes build files beside the source, and tests never touch your checkout.
src="$tmp/src"
mkdir -p "$src" && (cd "$code" && tar cf - --exclude=.git --exclude=build --exclude='*.egg-info' --exclude=__pycache__ \
    --exclude=data/local --exclude=data/zones garden data pyproject.toml README.md LICENSE) | (cd "$src" && tar xf -)
venv="$tmp/venv"
if ! { "$python" -m venv --system-site-packages "$venv" && (cd "$src" && "$venv/bin/pip" install -q --no-deps --no-build-isolation -e .); } >"$tmp/pip.log" 2>&1; then
    echo "1..0 # SKIP could not make a virtualenv and pip install -e . here: $(tail -1 "$tmp/pip.log")"; exit 0
fi

like "$(grep -m1 '^name' "$src/pyproject.toml") / $("$venv/bin/pip" show garden-plan 2>&1 | head -1) / $(ls "$venv/bin" | grep -c '^garden$')" \
     '^name = "garden-plan" .* / Name: garden-plan / 1$' \
     "pyproject.toml names the package garden-plan; pip install -e . records it, and the command is still garden"
like "$("$venv/bin/garden" --version) / $(cd "$tmp" && "$venv/bin/garden" doctor --quick 2>&1 | grep 'installed in this environment')" \
     "^garden [0-9].* / ok +garden-plan [0-9][^ ]* installed in this environment$" \
     "garden --version and garden doctor find it under its name"

site=$("$venv/bin/python" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
mkdir -p "$site/garden-0.70.0.dist-info"
printf 'Metadata-Version: 2.1\nName: garden\nVersion: 0.70.0\n' > "$site/garden-0.70.0.dist-info/METADATA"
both=$(cd "$tmp" && "$venv/bin/garden" doctor --quick 2>&1 | tr '\n' ' ')
like "$both" "WARN +an install under garden's old name \(garden 0\.70\.0\) is still in this environment, beside garden-plan +-> pip uninstall -y garden && pip install -e \." \
     "an environment that still has the old garden package: doctor warns, with the commands that remove it"
rm -rf "$site/garden-0.70.0.dist-info"

is "$("$venv/bin/garden-plan" --version)" "$("$venv/bin/garden" --version)" "garden-plan runs the same command as garden"
(cd "$src" && "$venv/bin/pip" wheel -q --no-deps --no-build-isolation -w "$tmp/dist" .) >/dev/null 2>&1
like "$(ls "$tmp/dist")" "^garden_plan-[0-9].*\.whl$" "the files pip builds are named for the package: garden_plan-….whl (and .tar.gz)"
