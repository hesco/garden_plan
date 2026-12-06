"""Shared helpers: UNO connection (port from env) and layout detection, so the build adapts to local edits."""
import os,sys,uno
from com.sun.star.beans import PropertyValue
PORT=int(os.environ.get("GARDEN_UNO_PORT","2002"))
def pv(n,v):
    x=PropertyValue();x.Name=n;x.Value=v;return x
def connect():
    ctx=uno.getComponentContext()
    r=ctx.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver",ctx)
    c=r.resolve(f"uno:socket,host=localhost,port={PORT};urp;StarOffice.ComponentContext")
    return c.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop",c)
def plan_sheet(S):
    """The planner sheet: 'Plantings' once the workbook has been split into Varieties + Plantings, else the old 'Plan'."""
    return S.getByName("Plantings") if S.hasByName("Plantings") else S.getByName("Plan")
def load_doc(d,path):
    """Open a document hidden. A stale/foreign lock file or a half-started LibreOffice makes the load return None;
    work on a private copy (no lock file to trip over) and retry before giving up with a readable message."""
    import shutil,tempfile,time
    last=None
    for attempt in range(4):
        src=path
        if attempt>=1:
            tmp=tempfile.mkdtemp(prefix="gp_"); src=os.path.join(tmp,os.path.basename(path)); shutil.copy(path,src)
        try:
            doc=d.loadComponentFromURL("file://"+src,"_blank",0,(pv("Hidden",True),pv("ReadOnly",attempt>=1 and False),pv("UpdateDocMode",0)))
        except Exception as ex: doc=None; last=ex
        if doc is not None: return doc
        time.sleep(3)
    sys.exit(f"LibreOffice could not open {path} ({last or 'load returned nothing'}). Is the file damaged, or is another soffice process still running? "
             "Try: pkill -f soffice, delete any .~lock.*# files next to the workbook, then rerun.")
def cn(n):
    s="";n+=1
    while n: n,rem=divmod(n-1,26); s=chr(65+rem)+s
    return s
def used_end(sh):
    cur=sh.createCursor(); cur.gotoEndOfUsedArea(False)
    return cur.RangeAddress.EndColumn, cur.RangeAddress.EndRow      # 0-based
def find_row(sh,col,text,start=0,stop=None):
    """1-based row whose cell in column index `col` equals text, or None"""
    stop=stop or used_end(sh)[1]+1
    for i in range(start,stop+1):
        if sh.getCellByPosition(col,i).String==text: return i+1
    return None
def last_row_with(sh,col,first_row=1):
    """1-based last row (>= first_row) whose column `col` cell is non-empty, scanning up from the used-area end"""
    for i in range(used_end(sh)[1],first_row-2,-1):
        if sh.getCellByPosition(col,i).String!="": return i+1
    return first_row-1
def last_header_col(sh,row):
    """0-based index of the last contiguous non-empty header cell in 1-based `row`"""
    j=0
    while sh.getCellByPosition(j+1,row-1).String!="": j+=1
    return j
def chart_cell_box(sh):
    """(first_col,first_row,last_col,last_row) 0-based of the cells covered by the sheet's chart frames"""
    X1=Y1=10**12; X2=Y2=-1
    for i in range(sh.DrawPage.Count):
        s=sh.DrawPage.getByIndex(i)
        if not s.supportsService("com.sun.star.drawing.OLE2Shape") and "Chart" not in s.Name and "Object" not in s.Name: continue
        X1=min(X1,s.Position.X);Y1=min(Y1,s.Position.Y);X2=max(X2,s.Position.X+s.Size.Width);Y2=max(Y2,s.Position.Y+s.Size.Height)
    if X2<0: return None
    ec,er=used_end(sh); ec=max(ec,60); er=max(er,300)
    def colat(x,end):
        for j in range(ec+1):
            c=sh.getCellByPosition(j,0).Position.X; w=sh.Columns.getByIndex(j).Width
            if (c+w>=x if end else c+w>x): return j
        return ec
    def rowat(y,end):
        for j in range(er+1):
            c=sh.getCellByPosition(0,j).Position.Y; h=sh.Rows.getByIndex(j).Height
            if (c+h>=y if end else c+h>y): return j
        return er
    return colat(X1,False),rowat(Y1,False),colat(X2,True),rowat(Y2,True)

def find_header(sh,must=("bags_to_plant","species_variety")):
    """1-based number of the header row: the first of the top 40 rows holding all the `must` names (any column)."""
    for r in range(40):
        vals={sh.getCellByPosition(i,r).String for i in range(150)}
        if all(m in vals for m in must): return r+1
    names=[[sh.getCellByPosition(i,r).String for i in range(6)] for r in range(8)]
    sys.exit(f"Could not find the header row (needs the cells {must}) on sheet '{sh.Name}'. First rows seen: {names}\n"
             "Is this the right file, and does the Plan sheet still have these column names?")
def header_map(sh,row=None):
    """{header text: (letter, 0-based index)} for the header row (1-based `row`; auto-detected when omitted)"""
    row=row or find_header(sh)
    m={}
    for i in range(150):
        t=sh.getCellByPosition(i,row-1).String
        if t: m[t]=(cn(i),i)
    return m
def set_pair_check(pl,last):
    """(Re)write pair_check on every Plan row 5..last. Seed rows (start indoors) and starts rows (transplant) of one
    planting share a planting_id; both rows must carry the same bags_to_plant."""
    h=header_map(pl); B=h["bags_to_plant"][0]; E=h["row_type"][0]; J=h["planting_id"][0]; P=h["pair_check"][0]
    for r_ in range(find_header(pl)+1,last+1):
        oth=f'(SUMIFS(${B}$5:${B}${last};${J}$5:${J}${last};{J}{r_})-{B}{r_})'
        pl.getCellRangeByName(f"{P}{r_}").Formula=(
         f'=IF(COUNTIF(${J}$5:${J}${last};{J}{r_})<2;"";IF({B}{r_}={oth};"ok";'
         f'IF({B}{r_}<{oth};"MISMATCH: raise this row to "&{oth}&" to match the "&IF({E}{r_}="start indoors";"starts row";"seed row");'
         f'"MISMATCH: set the "&IF({E}{r_}="start indoors";"starts row";"seed row")&" to "&{B}{r_})))')
