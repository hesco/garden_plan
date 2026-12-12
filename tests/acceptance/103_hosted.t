#!/usr/bin/env bash
# Acceptance for #103 (hosted garden). The hosted service is tested in tests/serverspec/ (#103); here, what the local garden promises.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/103_hosted.t      or   bash tests/acceptance/103_hosted.t
# In tests/serverspec/ once there is a host: accounts and private gardens, sharing, CSRF and rate limits, two editors,
# backups to git, shared program data.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
fixture="$here/../fixtures/garden_plan_2027.ods"
python=$(dirname "$GARDEN")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
code=$(g config paths | sed -n 's/^ *program (code) *//p')

plan 2

TODO="#25 (PR #95): garden serve"
like "$(g serve --help)" "127\.0\.0\.1" "the local garden serve stays a single-user tool on 127.0.0.1"
TODO="#103: hosted garden (tests/serverspec/)"
like "$(ls "$code"/docs/ 2>/dev/null)" "host" "a documented deployment behind a reverse proxy with HTTPS, as a systemd service"
