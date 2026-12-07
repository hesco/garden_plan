# Minimal TAP helpers for bash acceptance tests (no dependencies). Run with: prove tests/acceptance/
# A test marked with TODO="reason" before it reports "# TODO reason": a known gap, counted but not a failure.
_n=0
plan() { echo "1..$1"; }
_report() {   # _report STATUS DESCRIPTION
    _n=$((_n + 1))
    local todo=""
    [ -n "${TODO:-}" ] && todo=" # TODO ${TODO}"
    local desc=${2//#/\\#}              # a bare # would start a TAP directive
    echo "$1 $_n - $desc$todo"
}
ok()     { if [ "$1" -eq 0 ]; then _report ok "$2"; else _report "not ok" "$2"; fi; }
is()     { if [ "$1" = "$2" ]; then _report ok "$3"; else _report "not ok" "$3"; diag "got:      '$1'"; diag "expected: '$2'"; fi; }
like()   { if printf '%s' "$1" | grep -qE -- "$2"; then _report ok "$3"; else _report "not ok" "$3"; diag "no match for /$2/ in:"; printf '%s\n' "$1" | sed 's/^/#   /' | head -25; fi; }
unlike() { if printf '%s' "$1" | grep -qE -- "$2"; then _report "not ok" "$3"; diag "unexpected /$2/"; else _report ok "$3"; fi; }
skip()   { _n=$((_n + 1)); echo "ok $_n # SKIP $1"; }
diag()   { echo "# $*"; }
