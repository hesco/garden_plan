#!/usr/bin/env bash
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)
python="$(dirname "$GARDEN")/python3"
[ -x "$python" ] || python=python3

plan 3

# The setup step behind `garden dev try N` ("== garden in its own venv"), run on its own: a full try needs a pull
# request to fetch from GitHub. PIP_NO_INDEX keeps pip off the network, so it can only succeed with what it finds.
result=$(cd "$code" && PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 "$python" -m unittest -q \
    tests.unit.test_dev_try_venv.MakeVenvTest.test_your_packages_are_found_before_pip_runs 2>&1 | tail -1)
like "$result" "^OK" \
     "With a venv of yours found, its packages are linked into the try's venv before garden is installed, so pip downloads nothing"

skip "needs a pull request to fetch (garden dev try N); 0176_dev_try.t checks the try's garden is first on PATH, and the order of the try's own packages before yours is unchanged"

result=$(cd "$code" && PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 "$python" -m unittest -q \
    tests.unit.test_dev_try_venv.MakeVenvTest.test_without_a_venv_of_yours_it_falls_back_as_before 2>&1 | tail -1)
like "$result" "^OK" \
     "Without a venv of yours, the try is made as before (pip installs what's missing, or links the source when offline)"

# ---------------------------------------------------------------------------------------------------------------------
# Acceptance for #313: `garden dev try` links your venv's packages before installing garden (@hesco, 2026-12-17: the
# setup "took forever", the CPU busy). One test per checkbox in the ticket.
# ---------------------------------------------------------------------------------------------------------------------
