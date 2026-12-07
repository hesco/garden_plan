#!/bin/bash
# Smoke-test an installed garden package (#38), as a new gardener would use it:
#   packaging/smoke_test.sh [--full]
#
# Run it after installing the package (apt install ./garden_*.deb) in a clean container or VM, as a user with an
# empty home. --full also builds the workbook (needs LibreOffice and python3-uno) and, when Playwright's Chromium is
# installed, the report. Exits non-zero at the first failure.
set -euo pipefail

FULL=${1:-}
GARDEN=${GARDEN:-/usr/bin/garden}
export HOME=${SMOKE_HOME:-$(mktemp -d)}
mkdir -p "$HOME"
export GIT_AUTHOR_NAME=smoke GIT_AUTHOR_EMAIL=smoke@example.org GIT_COMMITTER_NAME=smoke GIT_COMMITTER_EMAIL=smoke@example.org
WORKSPACE="$HOME/garden_plan"

step() { echo "== $*"; }

step "version"
"$GARDEN" --version

step "doctor (the command is package-managed: nothing to link)"
"$GARDEN" doctor --quick | tee "$HOME/doctor.txt" || true
grep -q "installed by a package manager" "$HOME/doctor.txt"

step "init"
"$GARDEN" init "$WORKSPACE" --non-interactive --no-link --postal 30291
cd "$WORKSPACE"

step "site lookup (needs the zone tables in the package)"
if "$GARDEN" site lookup 30291; then
    echo "zone tables present"
else
    echo "WARNING: no zone tables in this package (garden site build before packaging ships them)"
fi

step "plant"
"$GARDEN" plant templates | head -5
"$GARDEN" plant enable "Kale (variety TBD)" -y
"$GARDEN" plant list | head -5

step "save"
"$GARDEN" save -m "smoke test" || [ $? -eq 3 ]

if [ "$FULL" = "--full" ]; then
    step "sheet build"
    "$GARDEN" sheet build
    if /usr/bin/python3 -c "import playwright" 2>/dev/null; then
        step "report build"
        "$GARDEN" report build
        ls -l data/local/out/report/*.pdf
    else
        echo "== report build skipped: Playwright is not installed (Debian does not package it; garden doctor says how)"
    fi
fi

step "passed"
