"""Cell-by-cell comparison of two garden_plan workbooks (values as LibreOffice last calculated them).

    python3 tests/compare_ods.py A.ods B.ods [--sheets Weekly,Budget] [--rel 0]

Prints the differing cells per sheet; exit 1 if any differ. Used by the sheet acceptance test."""
import argparse, math, os, sys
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


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--sheets")
    ap.add_argument("--rel", type=float, default=0.0)
    ap.add_argument("-n", type=int, default=8, help="cells shown per sheet")
    x = ap.parse_args()
    res = compare(x.a, x.b, x.sheets.split(",") if x.sheets else None, x.rel)
    for name, d in res.items():
        print("%s: %d cell(s) differ" % (name, len(d)))
        for cell, va, vb in d[:x.n]:
            print("   %-7s %r  |  %r" % (cell, va, vb))
    print("identical" if not res else "%d sheet(s) differ" % len(res))
    sys.exit(1 if res else 0)
