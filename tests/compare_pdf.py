"""Compare the text of two report PDFs page by page.   python3 tests/compare_pdf.py A.pdf B.pdf"""
import difflib, sys
from pypdf import PdfReader


def pages(p):
    return [(pg.extract_text() or "") for pg in PdfReader(p).pages]


if __name__ == "__main__":
    a, b = pages(sys.argv[1]), pages(sys.argv[2])
    bad = 0
    if len(a) != len(b):
        print("page count %d vs %d" % (len(a), len(b)))
        bad += 1
    for i, (x, y) in enumerate(zip(a, b), start=1):
        if x != y:
            bad += 1
            print("page %d differs:" % i)
            for line in list(difflib.unified_diff(x.splitlines(), y.splitlines(), lineterm="", n=0))[2:12]:
                print("   " + line)
    print("%d page(s), %s" % (len(a), "identical text" if not bad else "%d difference(s)" % bad))
    sys.exit(1 if bad else 0)
