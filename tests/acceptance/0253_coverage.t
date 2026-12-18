#!/usr/bin/env bash
# Acceptance for #253: code coverage of the unit and acceptance tests (ci/coverage.sh, ci/run_tests.sh coverage).
# Works in a throwaway folder and a throwaway virtualenv; never your checkout's virtualenvs or results.
# The checks that measure need coverage.py (Debian: python3-coverage); without it they skip, and the check that
# coverage.sh says how to install it still runs.
# By hand (no script can do it): the first full report's totals are posted on #253 as the baseline.
#   prove tests/acceptance/0253_coverage.t      or   bash tests/acceptance/0253_coverage.t
here=$(cd "$(dirname "$0")" && pwd)
code=$(cd "$here/../.." && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME COVERAGE_PROCESS_START COVERAGE_FILE

plan 9

# A Python that can't import coverage, whatever is installed: a stand-in module that refuses to load.
mkdir -p "$tmp/no-coverage"
echo 'raise ImportError("coverage hidden by the test")' > "$tmp/no-coverage/coverage.py"
printf '#!/bin/sh\nPYTHONPATH="%s" exec "%s" "$@"\n' "$tmp/no-coverage" "$python" > "$tmp/python-without-coverage"
chmod +x "$tmp/python-without-coverage"
said=$("$code/ci/coverage.sh" --python "$tmp/python-without-coverage" --out "$tmp/none" 2>&1); status=$?
ok "$([ "$status" -eq 2 ] && printf '%s' "$said" | grep -q 'sudo apt install python3-coverage'; echo $?)" \
    "Without python3-coverage installed, the coverage run says how to install it and stops"
[ "$status" -eq 2 ] || diag "exit $status: $said"

like "$(grep -E '^\[ .* -eq 0 \] && STAGES=' "$code/ci/run_tests.sh")" "STAGES=\(unit-plain unit acceptance docs\)$" \
    "Without the coverage option, both suites run exactly as before (coverage is not a default stage)"

# A throwaway virtualenv that sees the system's packages (python3-coverage among them) and this checkout's garden.
venv="$tmp/venv"
"$python" -m venv --system-site-packages "$venv" >/dev/null 2>&1 || "$python" -m venv "$venv" >/dev/null 2>&1
site_packages=$("$venv/bin/python" -c "import sysconfig; print(sysconfig.get_paths()['purelib'])" 2>/dev/null)
[ -n "$site_packages" ] && echo "$code" > "$site_packages/garden-source.pth"

if ! "$venv/bin/python" -c "import coverage" 2>/dev/null; then
    for reason in "a combined report" "garden's own processes counted" "the HTML report" "no start-up error" "the run cleans up" \
                  "the CI stage"; do
        skip "$reason: needs coverage.py (sudo apt install python3-coverage)"
    done
    exit 0
fi

# A small acceptance suite of our own, so this check doesn't run the whole suite inside itself.
cat > "$tmp/0001_tiny.t" <<EOF
#!/usr/bin/env bash
. "$here/tap.sh"
plan 2
"\$GARDEN" --version >/dev/null 2>&1; ok \$? "garden --version"
"\$GARDEN" --help >/dev/null 2>&1; ok \$? "garden --help"
EOF

ran=$("$code/ci/coverage.sh" --python "$venv/bin/python" --out "$tmp/results" --acceptance --tests "$tmp/0001_tiny.t" 2>&1)
like "$(cat "$tmp/results/report.txt" 2>/dev/null)" "TOTAL +[0-9]+" \
    "ci/run_tests.sh coverage runs both suites under coverage and prints one combined report: lines run, per module in garden/"

like "$(grep -E '^garden/cli\.py' "$tmp/results/report.txt" 2>/dev/null)" "[1-9][0-9.]*%$" \
    "The acceptance tests' garden processes are counted: a module only the acceptance tests reach shows as covered"

ok "$([ -f "$tmp/results/html/index.html" ] && [ -s "$tmp/results/total.txt" ]; echo $?)" \
    "An HTML report is written to a folder outside the checkout's tracked files (the --out folder)"

unlike "$(cat "$tmp/results/acceptance.txt" 2>/dev/null) $ran" "Error processing line" \
    "No Python process prints a start-up error while it is measured (the virtualenv sees the system's coverage.py)"

ok "$([ ! -e "$site_packages/garden-coverage.pth" ]; echo $?)" \
    "After the run the virtualenv is as it was: the line that starts coverage is gone"

like "$(printf '%s' "$ran" | tr '\n' ' ')" "took [0-9]+m [0-9]{2}s.* of garden/ \(lines and branches\), in [0-9]+m [0-9]{2}s" \
     "Each part of the run says how long it took, and the last line the whole run (@hesco, 2026-12-18)"

like "$(grep -A8 "stage('Coverage')" "$code/Jenkinsfile")" "ci/run_tests.sh coverage" \
    "Jenkins runs the coverage stage and keeps its results (ci-results/** is archived)"
