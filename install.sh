#!/bin/sh
# Install garden from this checkout (#44): a virtualenv that can see LibreOffice's python3-uno, garden installed into
# it, and the `garden` command linked onto your PATH.
#
#   sh install.sh                 # into ./.venv, editable (a `git pull` updates garden)
#   sh install.sh --copy          # a non-editable copy, like a package would be
#   sh install.sh --venv DIR      # somewhere else
#
# Needs: python3 with venv (Debian: sudo apt install python3-venv). Optional: libreoffice-calc python3-uno (the
# spreadsheet), python3-pypdf python3-matplotlib and Playwright's Chromium (the report). `garden doctor` says what is
# missing and how to add it.
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
VENV="$HERE/.venv"
EDITABLE="-e"
while [ $# -gt 0 ]; do
    case "$1" in
        --copy) EDITABLE="" ;;
        --venv) shift; VENV=$1 ;;
        -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
        *) echo "unknown option: $1 (see --help)"; exit 2 ;;
    esac
    shift
done

# The system Python: python3-uno belongs to it, and the venv sees it through --system-site-packages
PYTHON=/usr/bin/python3
[ -x "$PYTHON" ] || PYTHON=$(command -v python3)

if [ ! -x "$VENV/bin/python" ]; then
    echo "== making the virtualenv $VENV"
    "$PYTHON" -m venv --system-site-packages "$VENV"
fi

echo "== installing garden${EDITABLE:+ (editable)}"
# --no-build-isolation uses the setuptools already there (works offline); fall back to pip's own build environment
"$VENV/bin/pip" install --quiet --no-build-isolation $EDITABLE "$HERE" 2>/dev/null \
    || "$VENV/bin/pip" install --quiet $EDITABLE "$HERE"

echo "== the garden command"
"$VENV/bin/garden" doctor --fix-link --quick || true

cat <<EOF

Installed $("$VENV/bin/garden" --version).
For the report: $VENV/bin/pip install playwright && $VENV/bin/python -m playwright install chromium
Next: garden init   (creates your garden; see README.md "Try it")
EOF
