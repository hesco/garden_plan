"""Stamp 'Page N of M' at the bottom right of every page except the cover (so numbering is right wherever a sheet ends up).
Used by build_report.py; needs only pypdf + playwright."""
import os
from pypdf import PdfReader,PdfWriter
def stamp(src,dst,skip_first=True,pos=None):
    """pos: optional list (one per page) of (right_pt,bottom_pt); default (36,14)."""
    r=PdfReader(src); M=len(r.pages)
    sizes=sorted({(round(float(p.mediabox.width)),round(float(p.mediabox.height))) for p in r.pages})
    from playwright.sync_api import sync_playwright
    ov={}
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        for (w,h) in sizes:
            html="<!doctype html><meta charset='utf-8'><style>@page{size:%dpt %dpt;margin:0}body{margin:0}.p{width:%dpt;height:%dpt;position:relative;page-break-after:always;overflow:hidden}.n{position:absolute;right:var(--r);bottom:var(--b);font:8pt Helvetica,Arial,sans-serif;color:#5b6a60}</style><body>"%(w,h,w,h,)
            html+="".join(f"<div class='p'><div class='n' style='--r:{(pos[i] if pos else (36,14))[0]}pt;--b:{(pos[i] if pos else (36,14))[1]}pt'>Page {i+1} of {M}</div></div>" for i in range(M))
            f=os.path.abspath(dst)+f".{w}x{h}.html"; open(f,"w").write(html)
            pg=b.new_page(); pg.goto("file://"+f)
            pdf=f+".pdf"; pg.pdf(path=pdf,width=f"{w/72:.4f}in",height=f"{h/72:.4f}in",print_background=False,margin={"top":"0","bottom":"0","left":"0","right":"0"})
            import io; ov[(w,h)]=PdfReader(io.BytesIO(open(pdf,'rb').read())); os.remove(f); os.remove(pdf)
        b.close()
    w_=PdfWriter()
    for i,p in enumerate(r.pages):
        if not(skip_first and i==0):
            p.merge_page(ov[(round(float(p.mediabox.width)),round(float(p.mediabox.height)))].pages[i])
        w_.add_page(p)
    return w_
