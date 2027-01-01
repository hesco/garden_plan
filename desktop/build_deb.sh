#!/usr/bin/env bash
# Build the desktop app as a .deb, in desktop/out/, and check its Python half serves a first garden.
set -euo pipefail

repository=$(cd "$(dirname "$0")/.." && pwd)
tauri_folder="$repository/desktop/src-tauri"
out_folder="$repository/desktop/out"


tauri_cli() {
    if cargo tauri --version >/dev/null 2>&1; then
        cargo tauri "$@"
        return
    fi

    if command -v npx >/dev/null 2>&1; then
        npx --yes @tauri-apps/cli@2 "$@"
        return
    fi

    echo "build_deb: no Tauri CLI: cargo install tauri-cli --version '^2' --locked (or install Node, for npx)" >&2
    exit 1
}


check_prerequisites() {
    local missing=()

    for command_name in cargo python3 git pkg-config dpkg-deb curl; do
        command -v "$command_name" >/dev/null 2>&1 || missing+=("$command_name")
    done

    for library in webkit2gtk-4.1 librsvg-2.0; do
        pkg-config --exists "$library" 2>/dev/null || missing+=("$library (its -dev package)")
    done

    if [ "${#missing[@]}" -gt 0 ]; then
        echo "build_deb: missing: ${missing[*]}" >&2
        echo "build_deb: desktop/Dockerfile lists everything the build needs" >&2
        exit 1
    fi
}


build() {
    "$repository/desktop/stage_python.sh"

    local package_version
    package_version=$(cd "$repository" && desktop/package_version.sh)
    echo "build_deb: package version $package_version"

    cd "$tauri_folder"
    rm -f -- "$tauri_folder"/target/release/bundle/deb/*.deb   # target/ is kept between builds: only this one's .deb
    tauri_cli icon "$repository/desktop/icon.png" --output "$tauri_folder/icons"
    tauri_cli build --bundles deb --config "{\"version\":\"$package_version\"}"

    rm -rf -- "$out_folder"
    mkdir -p "$out_folder"
    cp "$tauri_folder"/target/release/bundle/deb/*.deb "$out_folder/"
}


show_contents() {
    local package=$1

    ls -l "$package"
    dpkg-deb --info "$package"
    dpkg-deb --contents "$package" | grep -v '/python/garden/\|/python/data/' || true
}


free_port() {
    python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'
}


check_python_half() {
    local unpacked_root=$1
    local python_half="$unpacked_root/usr/lib/Garden/python"
    local scratch_home
    local port
    local server

    scratch_home=$(mktemp -d)
    port=$(free_port)

    (cd "$scratch_home" && HOME="$scratch_home" PYTHONPATH="$python_half" \
        python3 "$python_half/garden_desktop.py" "$port" > "$scratch_home/serve.log" 2>&1) &
    server=$!

    for attempt in $(seq 1 60); do
        curl -sf -o /dev/null "http://127.0.0.1:$port/" && break
        sleep 1
    done

    local page
    page=$(curl -sf "http://127.0.0.1:$port/" || true)
    kill "$server" 2>/dev/null || true
    wait "$server" 2>/dev/null || true

    tail -3 "$scratch_home/serve.log"
    rm -rf -- "$scratch_home"

    echo "$page" | grep -o '<title>[^<]*</title>' || { echo "build_deb: the Python half served no page" >&2; exit 1; }
    echo "$page" | grep -o '<footer[^>]*>[^<]*</footer>'
}


check_package() {
    local packages=("$out_folder"/*.deb)
    if [ "${#packages[@]}" -ne 1 ] || [ ! -f "${packages[0]}" ]; then
        echo "build_deb: expected one .deb in $out_folder, found: ${packages[*]}" >&2
        exit 1
    fi

    local package=${packages[0]}
    show_contents "$package"

    local unpacked_root
    unpacked_root=$(mktemp -d)
    dpkg-deb -x "$package" "$unpacked_root"
    check_python_half "$unpacked_root"
    rm -rf -- "$unpacked_root"

    echo "build_deb: built and checked $package"
}


main() {
    case "${1:-all}" in
        all)
            check_prerequisites
            build
            check_package
            ;;
        check)
            check_package
            ;;
        *)
            echo "usage: desktop/build_deb.sh [all|check]" >&2
            exit 2
            ;;
    esac
}

main "$@"

# ---------------------------------------------------------------------------------------------------------------------
# desktop/build_deb.sh: the one recipe for the desktop .deb, used the same way by hand, by Jenkins
# (Jenkinsfile.build_garden_packages) and by GitHub (.github/workflows/desktop-deb.yml).
#
# all (default)        check the tools, build, then check the package. "check" checks a package already in desktop/out/.
# tauri_cli            the Tauri CLI from Cargo (`cargo tauri`, as the Jenkins image has it), else from Node (npx).
# check_prerequisites  names every missing tool at once, rather than failing on the first.
# build                stages the Python half, makes the icons from desktop/icon.png, builds with the version from
#                      `git describe` (desktop/package_version.sh), and copies the .deb to desktop/out/. Earlier
#                      builds' .debs are cleared from Tauri's bundle folder first, since CI keeps target/ between builds.
# check_package        lists what the .deb holds, unpacks it (no install, so no root needed), and starts its Python
#                      half in a throwaway home folder on a free port: a first garden must be made and served, and
#                      the page's footer shows the version and the garden's name.
