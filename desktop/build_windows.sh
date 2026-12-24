#!/usr/bin/env bash
# Build the desktop app for Windows (MSI and NSIS installers), in desktop/out/. Runs on GitHub's Windows runner, in
# Git's bash (#366). The Python half is frozen with PyInstaller, so the installers need no Python on the computer.
set -euo pipefail

repository=$(cd "$(dirname "$0")/.." && pwd)
tauri_folder="$repository/desktop/src-tauri"
staged="$tauri_folder/python"
work="$repository/desktop/build-windows"
out_folder="$repository/desktop/out"


windows_path() {
    # Git's bash writes /d/a/garden_plan; Windows programs (PyInstaller) want D:/a/garden_plan.
    if command -v cygpath >/dev/null 2>&1; then
        cygpath -m "$1"
    else
        echo "$1"
    fi
}


tauri_cli() {
    npx --yes @tauri-apps/cli@2 "$@"
}


freeze_python_half() {
    rm -rf -- "$staged" "$work"
    mkdir -p "$staged" "$work"

    git -C "$repository" describe --tags --always > "$repository/garden/_version_stamp"

    local repository_for_python
    repository_for_python=$(windows_path "$repository")

    python -m PyInstaller \
        --noconfirm \
        --onedir \
        --console \
        --name garden-server \
        --distpath "$(windows_path "$staged")" \
        --workpath "$(windows_path "$work")" \
        --specpath "$(windows_path "$work")" \
        --paths "$repository_for_python" \
        --collect-submodules garden \
        --add-data "$repository_for_python/garden;garden" \
        --add-data "$repository_for_python/data;data" \
        --add-data "$repository_for_python/docs;docs" \
        --add-data "$repository_for_python/README.md;." \
        --hidden-import markdown_it \
        --collect-all dulwich \
        --hidden-import matplotlib.backends.backend_agg \
        --hidden-import matplotlib.backends.backend_svg \
        --hidden-import matplotlib.backends.backend_pdf \
        "$repository_for_python/desktop/launcher/garden_desktop.py"

    rm -rf -- "$staged/garden-server/_internal/data/local"
    rm -f -- "$repository/garden/_version_stamp"
}


build_installers() {
    local package_version
    package_version=$(cd "$repository" && desktop/package_version.sh)

    # An MSI's version takes only a number after the dash: 0.90.4-post.18 becomes 0.90.4-18.
    package_version=${package_version/-post./-}
    echo "build_windows: package version $package_version"

    cd "$tauri_folder"
    tauri_cli icon "$repository/desktop/icon.png" --output "$tauri_folder/icons"
    tauri_cli build --bundles msi,nsis --config "{\"version\":\"$package_version\"}"

    rm -rf -- "$out_folder"
    mkdir -p "$out_folder"
    cp "$tauri_folder"/target/release/bundle/msi/*.msi "$out_folder/"
    cp "$tauri_folder"/target/release/bundle/nsis/*.exe "$out_folder/"
}


freeze_python_half
build_installers
ls -l "$out_folder"

# -------------------------------------------------------------------------------------------------------------------
# build_windows.sh: the desktop app's Windows installers, from a checkout, on Windows with Git's bash.
#
# freeze_python_half
#   PyInstaller makes garden-server.exe and its _internal/ folder in desktop/src-tauri/python/garden-server/, the
#   folder tauri.conf.json ships as a resource. garden's package and its shipped data are copied in beside each
#   other under _internal/, where paths.shipped_data() looks (the folder above the package). --console keeps print()
#   working; the window starts it with no console showing (main.rs, CREATE_NO_WINDOW).
# build_installers
#   The same version as the .deb (desktop/package_version.sh); an MSI, and an NSIS installer that installs for one
#   user without administrator rights. Both are copied to desktop/out/.
