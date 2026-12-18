#!/usr/bin/env bash
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
python=${PYTHON:-python3}
"$python" -c "import pypdf" 2>/dev/null || { echo "1..0 # SKIP no pypdf for $python"; exit 0; }
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT

plan 2

found=$("$python" - "$code" <<'PYTHON'
import sys
sys.path.insert(0, sys.argv[1] + "/tests")
import compare_report_values as compare
with open(sys.argv[1] + "/tests/fixtures/kale_page_pypdf_5.4.0.txt", encoding="utf-8") as page:
    found = set(compare.values(page.read()))
lost = ["$14.90", "2027-06-07", "2027-07-22", "2028-02-28", "2028-03-18", "2028-04-23", "2028-07-22"]
print(" ".join(value for value in lost if value in found))
PYTHON
)
is "$found" '$14.90 2027-06-07 2027-07-22 2028-02-28 2028-03-18 2028-04-23 2028-07-22' \
   "The Kale page as pypdf 5.4.0 reads it gives all seven values that went missing"

"$python" -c "from pypdf import PdfWriter; writer = PdfWriter(); writer.add_blank_page(612, 792); writer.write('$tmp/blank.pdf')"
compared=$("$python" "$code/tests/compare_report_values.py" "$code/tests/fixtures/legacy_report_values_2027.json" "$tmp/blank.pdf")
like "$(printf '%s\n' "$compared" | head -n 1)" \
     "^read with pypdf [0-9]+\.[0-9]+.* \(frozen values: pypdf " \
     "The reader is named: the comparison says which pypdf read the pages, and which read the frozen values"

# By hand, on @hesco's Debian (pypdf 5.4.0): sh tests/acceptance_report.sh ends PASSED.

# ---------------------------------------------------------------------------------------------------------------------
# Acceptance for #126: the report acceptance test reads the report the same with pypdf 5 (Debian's 5.4.0) as with
# pypdf 6. pypdf 5 spaces out letter-spaced text ("$ 1 4 . 9 0"); compare_report_values.py closes it up, and names the
# pypdf that read the pages. tests/fixtures/kale_page_pypdf_5.4.0.txt is the Kale page as @hesco's pypdf read it.
#   prove tests/acceptance/0126_report_reader.t
# ---------------------------------------------------------------------------------------------------------------------
