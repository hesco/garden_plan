#!/bin/bash
# Build garden's Debian package (#38):  packaging/build_deb.sh [OUTDIR]
#
# garden is pure Python, so the package installs it into /usr/lib/python3/dist-packages (any Python 3 the
# distribution has), with the command as /usr/bin/garden. The reference data and the legacy report scripts ride
# inside the package (garden/_data, #44). Run it in a git checkout with tags (the version comes
# from `git describe --tags`); build the site tables first (`garden site build`) if they should ship.
#
# Needs: python3 with pip and setuptools, dpkg-deb. Writes OUTDIR/garden_VERSION_all.deb (default dist/).
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=$(mkdir -p "${1:-$ROOT/dist}" && cd "${1:-$ROOT/dist}" && pwd)
PYTHON=${PYTHON:-/usr/bin/python3}
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

version_for_debian() {   # 0.22.0-3-gabc1234 -> 0.22.0+3.gabc1234 (Debian forbids "-" in a native version)
    "$PYTHON" -c "import sys; sys.path.insert(0, '$ROOT'); from garden import version; print(version.describe())" \
        | sed -e 's/-\([0-9]*\)-g/+\1.g/' -e 's/-dirty$/+dirty/' -e 's/-/./g'
}

VERSION=$(version_for_debian)
PACKAGE_ROOT="$WORK/garden_${VERSION}_all"
echo "== garden $VERSION"

echo "== wheel"
# setuptools builds in the checkout's build/ (gitignored) and reuses what is there, so a package could ship files since
# deleted from the source (it shipped every removed legacy script until this was added). Start from an empty build/.
rm -rf "$ROOT/build"
"$PYTHON" -m pip wheel --quiet --no-deps --no-build-isolation -w "$WORK/wheel" "$ROOT"
WHEEL=$(ls "$WORK"/wheel/garden-*.whl)

echo "== files"
mkdir -p "$PACKAGE_ROOT/usr/lib/python3/dist-packages" "$PACKAGE_ROOT/usr/bin" "$PACKAGE_ROOT/DEBIAN" \
         "$PACKAGE_ROOT/usr/share/doc/garden"
"$PYTHON" -m pip install --quiet --no-deps --no-compile --target "$PACKAGE_ROOT/usr/lib/python3/dist-packages" "$WHEEL"
rm -rf "$PACKAGE_ROOT"/usr/lib/python3/dist-packages/bin
rm -f "$PACKAGE_ROOT"/usr/lib/python3/dist-packages/*.dist-info/{RECORD,direct_url.json,INSTALLER}
echo dpkg > "$(echo "$PACKAGE_ROOT"/usr/lib/python3/dist-packages/*.dist-info)/INSTALLER"

cat > "$PACKAGE_ROOT/usr/bin/garden" <<'EOF'
#!/usr/bin/python3
# garden, installed by the Debian package
import sys
from garden.cli import main
sys.exit(main())
EOF
chmod 755 "$PACKAGE_ROOT/usr/bin/garden"

cp "$ROOT/README.md" "$ROOT/Usage.md" "$PACKAGE_ROOT/usr/share/doc/garden/"
sed "s/@VERSION@/$VERSION/" "$ROOT/packaging/debian/copyright" > "$PACKAGE_ROOT/usr/share/doc/garden/copyright"
if [ -f "$ROOT/data/zones/SOURCES.md" ]; then
    cp "$ROOT/data/zones/SOURCES.md" "$PACKAGE_ROOT/usr/share/doc/garden/zone_table_sources.md"
fi

INSTALLED_KB=$(du -sk "$PACKAGE_ROOT/usr" | cut -f1)
sed -e "s/@VERSION@/$VERSION/" -e "s/@INSTALLED_KB@/$INSTALLED_KB/" "$ROOT/packaging/debian/control" \
    > "$PACKAGE_ROOT/DEBIAN/control"
cp "$ROOT/packaging/debian/postinst" "$ROOT/packaging/debian/prerm" "$PACKAGE_ROOT/DEBIAN/"
chmod 755 "$PACKAGE_ROOT/DEBIAN/postinst" "$PACKAGE_ROOT/DEBIAN/prerm"

echo "== package"
dpkg-deb --root-owner-group --build "$PACKAGE_ROOT" "$OUT/garden_${VERSION}_all.deb" >/dev/null
cp "$WHEEL" "$OUT/"
echo "Wrote $OUT/garden_${VERSION}_all.deb and $OUT/$(basename "$WHEEL")"
