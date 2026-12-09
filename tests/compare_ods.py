"""Cell-by-cell comparison of two garden_plan workbooks (values as LibreOffice last calculated them).

    python3 tests/compare_ods.py A.ods B.ods [--sheets Weekly,Budget] [--rel 1e-4] [--expected FILE]

Prints the differing cells per sheet; exit 1 if any differ. Used by the sheet acceptance test.
--rel: numbers that agree to within this relative tolerance are equal (1e-4 = 0.01 %: floating-point drift and
constants like 28.3495 vs 28.349523 g/oz are not differences; a changed quantity, price or date is).
--expected: cells that differ on purpose, with the reason (tests/expected_sheet_differences.txt); they are counted,
not listed, and do not make the comparison fail."""
import argparse, math, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from garden.odsread import read_ods
from garden.imp_ods import col_letter

SKIP = {"Local baseline", "Plant images"}     # baseline is rewritten by local_data.py; images by the report build


def same(a, b, rel):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return a == b or (rel > 0 and math.isclose(a, b, rel_tol=rel, abs_tol=0))
    return a == b


def compare(pa, pb, sheets=None, rel=0.0):
    A, B = read_ods(pa, sheets), read_ods(pb, sheets)
    out = {}
    for name in sorted(set(A) | set(B)):
        if name in SKIP:
            continue
        if name not in A or name not in B:
            out[name] = [("sheet", "missing in " + ("A" if name not in A else "B"), None)]
            continue
        ra, rb = A[name], B[name]
        diffs = []
        for i in range(max(len(ra), len(rb))):
            xa, xb = ra[i] if i < len(ra) else [], rb[i] if i < len(rb) else []
            for j in range(max(len(xa), len(xb))):
                va = xa[j][0] if j < len(xa) else None
                vb = xb[j][0] if j < len(xb) else None
                if not same(va, vb, rel):
                    diffs.append(("%s%d" % (col_letter(j), i + 1), va, vb))
        if diffs:
            out[name] = diffs
    return out


def read_expected(path):
    """[(sheet, column, first row or None, last row or None, reason)] from an expected-differences file."""
    entries = []
    with open(path, encoding="utf-8") as listing:
        for line in listing:
            text, _, reason = line.partition("#")
            text = text.strip()
            if not text:
                continue
            sheet, _, cells = text.rpartition("!")
            match = re.match(r"^([A-Z]+)(?:(\d+)(?::\1?(\d+))?)?$", cells.strip())
            if not match:
                raise ValueError("%s: cannot read %r" % (path, text))
            column, first, last = match.group(1), match.group(2), match.group(3)
            first_row = int(first) if first else None
            last_row = int(last) if last else first_row
            entries.append((sheet, column, first_row, last_row, reason.strip()))
    return entries


def is_expected(sheet, cell, entries):
    column = cell.rstrip("0123456789")
    row = int(cell[len(column):])
    for entry_sheet, entry_column, first_row, last_row, _ in entries:
        if entry_sheet == sheet and entry_column == column and (first_row is None or first_row <= row <= last_row):
            return True
    return False


def split_expected(differences, entries):
    """(unexpected {sheet: [diff]}, number of expected differences)."""
    unexpected, expected_count = {}, 0
    for name, cells in differences.items():
        kept = [diff for diff in cells if not is_expected(name, diff[0], entries)]
        expected_count += len(cells) - len(kept)
        if kept:
            unexpected[name] = kept
    return unexpected, expected_count


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--sheets")
    ap.add_argument("--rel", type=float, default=0.0)
    ap.add_argument("-n", type=int, default=8, help="cells shown per sheet")
    ap.add_argument("--expected", metavar="FILE", help="cells that differ on purpose (counted, not listed)")
    x = ap.parse_args()
    res = compare(x.a, x.b, x.sheets.split(",") if x.sheets else None, x.rel)
    if x.expected:
        res, expected_count = split_expected(res, read_expected(x.expected))
        if expected_count:
            print("%d expected difference(s), each with its reason in %s" % (expected_count, x.expected))
    for name, d in res.items():
        print("%s: %d cell(s) differ" % (name, len(d)))
        for cell, va, vb in d[:x.n]:
            print("   %-7s %r  |  %r" % (cell, va, vb))
    print(("identical" if not x.expected else "no unexpected differences") if not res
          else "%d sheet(s) differ unexpectedly" % len(res))
    sys.exit(1 if res else 0)
