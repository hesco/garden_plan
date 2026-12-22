#!/usr/bin/env bash
# Copy the Python half into the folder Tauri packages (desktop/src-tauri/python/): the garden package, its shipped
# data, and the launcher. Run from the repository's top folder, before `tauri build`.
set -euo pipefail

repository=$(cd "$(dirname "$0")/.." && pwd)
staged="$repository/desktop/src-tauri/python"

rm -rf -- "$staged"
mkdir -p "$staged"

cp -r "$repository/garden" "$staged/garden"
cp -r "$repository/data" "$staged/data"
cp -r "$repository/docs" "$staged/docs"
cp "$repository/README.md" "$staged/README.md"
cp "$repository/desktop/launcher/garden_desktop.py" "$staged/garden_desktop.py"

git -C "$repository" describe --tags --always > "$staged/garden/_version_stamp"

rm -rf -- "$staged/data/local"
find "$staged" -name __pycache__ -type d -prune -exec rm -rf {} +

echo "staged the Python half of garden $(cat "$staged/garden/_version_stamp") in $staged ($(du -sh "$staged" | cut -f1))"
