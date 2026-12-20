# Shared by the desktop client's acceptance tests (#334): a throwaway garden served by `garden serve`, and the
# Playwright helpers that look at its pages. Sourced by each .t; notes at the bottom.
here_desktop=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
. "$here_desktop/../tap.sh"

GARDEN=${GARDEN:-garden}

platform_name() {
    case "$(uname -s)" in
        Linux) echo linux ;;
        Darwin) echo mac ;;
        MINGW* | MSYS* | CYGWIN*) echo windows ;;
        *) echo unknown ;;
    esac
}

# why these tests can't run here, or nothing when they can
cannot_run_because() {
    if [ "$GARDEN" != garden ] && ! command -v "$GARDEN" >/dev/null; then
        echo "GARDEN=$GARDEN isn't there or can't run"
        return
    fi
    if ! command -v "$GARDEN" >/dev/null; then
        echo "no garden command on PATH (activate the venv)"
        return
    fi
    if ! "$GARDEN" serve --help >/dev/null 2>&1; then
        echo "this garden has no garden serve yet (it comes with #101)"
        return
    fi
    if ! "$(desktop_python)" -c "import playwright.sync_api" 2>/dev/null; then
        echo "Playwright isn't installed for garden's Python (pip install playwright; playwright install chromium)"
        return
    fi
}

# the Python that runs garden: it has Playwright, as garden's report does
desktop_python() {
    local garden_path python
    garden_path=$(command -v "$GARDEN")
    python=$(dirname "$garden_path")/python3
    [ -x "$python" ] || python=python3
    echo "$python"
}

browser() {
    "$(desktop_python)" "$here_desktop/browser.py" "$@"
}

# a garden in a throwaway home, with two plantings enabled, served on a free port; sets $data, $server_url
serve_a_garden() {
    tmp_desktop=$(mktemp -d)
    trap stop_serving EXIT
    export HOME="$tmp_desktop/home" XDG_CONFIG_HOME="$tmp_desktop/home/.config" XDG_CACHE_HOME="$tmp_desktop/home/.cache"
    unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
    mkdir -p "$HOME"

    "$GARDEN" init "$tmp_desktop/garden" --non-interactive --no-default --no-link --year 2027 >/dev/null 2>&1
    data="$tmp_desktop/garden/data"
    # windows set by the 2027 frost dates, not by today, so the pages (and their screenshots) don't change by the day
    garden_here plant enable "Kale (variety TBD)" --window LSF27 --bags 2 --yes >/dev/null 2>&1
    garden_here plant enable "Beets (variety TBD)" --window LSF27 --bags 1 --yes >/dev/null 2>&1

    local port
    port=$("$(desktop_python)" -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])")
    garden_here serve --port "$port" > "$tmp_desktop/serve.log" 2>&1 &
    server_process=$!
    server_url="http://127.0.0.1:$port"
    browser wait "$server_url" || diag "garden serve didn't answer: $(tail -3 "$tmp_desktop/serve.log")"
}

garden_here() {
    "$GARDEN" --data-dir "$data" "$@"
}

stop_serving() {
    [ -n "${server_process:-}" ] && kill "$server_process" 2>/dev/null
    rm -rf "$tmp_desktop"
}

# skip the rest of a test file: N checks, with the reason
skip_all() {
    local count=$1 reason=$2 check
    for check in $(seq 1 "$count"); do
        skip "$reason"
    done
    exit 0
}

# desktop.sh: the desktop client's tests, shared.
#
# platform_name
#   linux, mac or windows: which folder holds this platform's screenshot baselines and native-window test.
# cannot_run_because
#   says why the tests can't run here (no garden, no garden serve before #101, no Playwright); empty when they can.
# desktop_python, browser
#   garden's own Python runs browser.py, the Playwright helper, so no second install is needed.
# serve_a_garden
#   a new garden for 2027 in a throwaway home, Kale (2 bags) and Beets (1 bag) enabled in their spring windows
#   (LSF27: the 2027 frost dates, not today), served by
#   `garden serve` on a free port of 127.0.0.1; stopped and removed when the test ends.
# garden_here
#   the garden command on that garden, to check what the window did (garden plant list).
