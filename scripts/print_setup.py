"""Set print areas, repeating headings and page setup, save the .ods, export the workbook part of the PDF.
Print ranges are detected from the workbook, so added or removed rows are picked up.
usage: python3 print_setup.py IN.ods OUT.ods OUT.pdf"""
import uno,sys,os
from com.sun.star.beans import PropertyValue
from com.sun.star.table import CellRangeAddress
IN,OUT,PDF=[os.path.abspath(a) for a in sys.argv[1:4]]
from gp_common import *
d=connect()
doc=load_doc(d,IN)
PS=doc.StyleFamilies.getByName("PageStyles")
def rng(sh,a): return sh.getCellRangeByName(a).RangeAddress

import math
def wrap_rows(sheet,a,first,last,width_cm=None):
    sh=doc.Sheets.getByName(sheet); rg=sh.getCellRangeByName(a); rg.IsTextWrapped=True
    for i in range(first-1,last): sh.Rows.getByIndex(i).OptimalHeight=True
def merge_wrap(sheet,a,width_cm=None,pt=10):
    sh=doc.Sheets.getByName(sheet); rg=sh.getCellRangeByName(a)
    ra=rg.RangeAddress; width_cm=sum(sh.Columns.getByIndex(j).Width for j in range(ra.StartColumn,ra.EndColumn+1))/1000
    first=rg.getCellByPosition(0,0)
    n=len(first.String)
    if n==0: return
    rg.merge(True); rg.IsTextWrapped=True
    rg.VertJustify=uno.Enum("com.sun.star.table.CellVertJustify","TOP")
    lines=max(1,math.ceil(n*0.0185*pt/width_cm*1.12))
    row=rg.RangeAddress.StartRow
    sh.Rows.getByIndex(row).OptimalHeight=False
    sh.Rows.getByIndex(row).Height=int(lines*pt*46)+80
# make long single-cell notes readable in print (wrap instead of running off the page)
# ---- detect the layout ----
S=doc.Sheets; PLN="Plantings" if S.hasByName("Plantings") else "Plan"
rmS,coS,stS,plS,wkS,buS=[S.getByName(n) for n in ("Read me","Columns","Settings",PLN,"Weekly","Budget")]
RM_LAST=last_row_with(rmS,0,1)
CO_HDR=find_row(coS,0,"column") or 4; CO_LAST=last_row_with(coS,0,CO_HDR); CO_COLS=last_header_col(coS,CO_HDR)
ST_LAST=last_row_with(stS,0,1); ST_COLS=used_end(stS)[0]
PL_HDR=find_row(plS,0,"species_variety") or 4; PL_LAST=last_row_with(plS,0,PL_HDR+1)
WK_HDR=find_row(wkS,0,"week_start") or 4; WK_LAST=last_row_with(wkS,0,WK_HDR); WK_COLS=last_header_col(wkS,WK_HDR)
BW_HDR=find_row(buS,0,"week_start") or 21; BW_LAST=last_row_with(buS,0,BW_HDR); BW_COLS=last_header_col(buS,BW_HDR)
CB=chart_cell_box(buS)
print("detected: Plan rows",PL_HDR+1,"-",PL_LAST,"| Weekly",WK_HDR,"-",WK_LAST,"| Budget weekly header row",BW_HDR,"-",BW_LAST,"| charts",CB)
# ---- make long single-cell notes readable in print (wrap instead of running off the page) ----
wrap_rows("Read me",f"A1:A{RM_LAST}",1,RM_LAST)
for i in range(0,RM_LAST): rmS.Rows.getByIndex(i).Height=int(rmS.Rows.getByIndex(i).Height*1.12)
# a few Budget weekly rows can be 2-4x taller than the rest; even them out so the table prints evenly
for i in range(BW_HDR,BW_LAST):
    if buS.Rows.getByIndex(i).Height>600: buS.Rows.getByIndex(i).Height=526
wrap_rows("Settings",f"C4:C{ST_LAST}",4,ST_LAST)
merge_wrap(PLN,"A2:G2"); merge_wrap(PLN,"A3:G3")
merge_wrap("Weekly",f"A2:{cn(WK_COLS)}2")
merge_wrap("Budget",f"A2:{cn(BW_COLS)}2")
def setup(sheet,landscape,areas,title_row=None,scale_x=1,page_scale=None):
    sh=doc.Sheets.getByName(sheet); ps=PS.getByName(sh.PageStyle)
    W,H=(27940,21590) if landscape else (21590,27940)
    ps.IsLandscape=landscape; ps.Width=W; ps.Height=H
    for m in("LeftMargin","RightMargin"): setattr(ps,m,1300)
    ps.TopMargin=1300; ps.BottomMargin=1300
    if page_scale: ps.ScaleToPagesX=0; ps.ScaleToPagesY=0; ps.PageScale=page_scale
    else: ps.ScaleToPagesX=scale_x; ps.ScaleToPagesY=0
    ps.CenterHorizontally=True
    ps.PrintGrid=False; ps.PrintHeaders=False
    ps.HeaderIsOn=False
    ps.FooterIsOn=True; ps.FooterIsShared=True; ps.FooterHeight=600; ps.FooterBodyDistance=200
    f=ps.RightPageFooterContent
    for part in (f.LeftText,f.CenterText,f.RightText): part.String=""
    f.LeftText.String=os.environ.get("GARDEN_PLAN_YEAR","2027")+" Grow-Bag Garden Plan"
    LABEL={"Read me":"Appendix B","Columns":"Appendix C","Plantings":"Appendix D","Plan":"Appendix D","Weekly":"Appendix E"}
    f.CenterText.String=(LABEL[sheet]+" \u00b7 "+sheet) if sheet in LABEL else sheet
    # page numbers are stamped on the final merged report (stamp_pages.py), so they stay right after reordering
    ps.RightPageFooterContent=f
    sh.setPrintAreas(tuple(rng(sh,a) for a in areas))
    if title_row:
        sh.setTitleRows(rng(sh,f"A{title_row}:A{title_row}")); sh.setPrintTitleRows(True)
    else: sh.setPrintTitleRows(False)
setup("Read me",False,[f"A1:A{RM_LAST}"],page_scale=72)
setup("Columns",True,[f"A1:{cn(CO_COLS)}{CO_LAST}"],title_row=CO_HDR)
setup("Settings",False,[f"A1:{cn(ST_COLS)}{ST_LAST}"])
setup(PLN,True,[f"A1:G{PL_LAST}"],title_row=PL_HDR)
setup("Weekly",False,[f"A1:{cn(WK_COLS)}{WK_LAST}"],title_row=WK_HDR)
areas=[f"A1:{cn(BW_COLS)}{BW_HDR-2}",f"A{BW_HDR-1}:{cn(BW_COLS)}{BW_LAST}"]
if CB: areas.append(f"{cn(CB[0])}{CB[1]+1}:{cn(CB[2])}{CB[3]+1}")
setup("Budget",True,areas,title_row=BW_HDR)
doc.storeToURL("file://"+OUT,(pv("FilterName","calc8"),))
for _n in ("Plant images","Varieties","Market Prices","Local data","Local baseline","Seed vendors","Seed costs"):
    if S.hasByName(_n): S.getByName(_n).IsVisible=False   # storage tab: kept in the workbook, left out of the PDF
fd=uno.Any("[]com.sun.star.beans.PropertyValue",tuple([pv("UseLosslessCompression",True)]))
doc.storeToURL("file://"+PDF,(pv("FilterName","calc_pdf_Export"),))
doc.close(True); print("ok")
