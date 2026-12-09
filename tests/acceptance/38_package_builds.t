#!/usr/bin/env bash
# Acceptance for #38 (a Debian package; PR #74): build_deb.sh makes a .deb with garden in dist-packages and
# /usr/bin/garden, and smoke_test.sh passes on it in a clean container. Builds from this checkout (a minute or so);
# the .deb goes to a throwaway folder.
#   prove tests/acceptance/38_package_builds.t      or   bash tests/acceptance/38_package_builds.t
# The container smoke test needs Docker (skipped without it). By hand: Jenkinsfile.build_garden_packages runs the
# build and the smoke test on Jenkins and archives the .deb (#38 Q1: the first run on the maintainer's Jenkins).
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
[ -x "$code/packaging/build_deb.sh" ] || { echo "1..0 # SKIP no packaging/build_deb.sh (not run from a checkout)"; exit 0; }
command -v dpkg-deb >/dev/null || { echo "1..0 # SKIP no dpkg-deb (Debian's packaging tools)"; exit 0; }

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT

plan 6

out=$("$code/packaging/build_deb.sh" "$tmp" 2>&1)
ok $? "packaging/build_deb.sh builds"
deb=$(ls "$tmp"/garden_*_all.deb 2>/dev/null | head -1)
ok $([ -n "$deb" ]; echo $?) "it makes a .deb: $(basename "${deb:-none}")"
contents=$(dpkg-deb -c "$deb" 2>/dev/null)
like "$contents" "\./usr/lib/python3/dist-packages/garden/cli\.py" "garden is in /usr/lib/python3/dist-packages"
like "$contents" "\./usr/bin/garden" "the command is /usr/bin/garden"
unlike "$contents" "/garden/_scripts/" "the removed legacy scripts are not in it (#116)"

if command -v docker >/dev/null && docker info >/dev/null 2>&1; then
    docker run --rm -v "$tmp:/deb:ro" -v "$code/packaging:/packaging:ro" debian:trixie bash -c \
        'apt-get update -qq && apt-get install -y -qq /deb/garden_*_all.deb >/dev/null && useradd -m gardener && su gardener -c "bash /packaging/smoke_test.sh"' \
        >"$tmp/smoke.log" 2>&1
    ok $? "smoke_test.sh passes on it in a clean container (log: $tmp/smoke.log)"
else
    skip "the container smoke test needs Docker"
fi
