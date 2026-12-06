#!/usr/bin/env python3
"""Local data: keeps your own researched / observed values from being overwritten, plus 'in the ground' tracking and the
pair auto-balance macro.   usage: local_data.py MODE IN.ods OUT.ods     MODE = setup | capture | apply
 setup   - adds the 'Local data' tab (and a hidden 'Local baseline' tab), the Plantings columns status + planted_date_actual
           (actual planting date, which replaces the calculated date for that row), and installs the pair macro.  Idempotent.
 capture - compares the workbook with the baseline saved by the last build; every value YOU changed since then (Varieties,
           Market Prices, Settings, Plantings inputs) is recorded on the 'Local data' tab (value, date; add the source yourself).
 apply   - writes every 'Local data' row back into its cell (wins over anything a rebuild regenerated), reports rows whose
           key was not found, then saves the new baseline.
Rule of thumb: edit the workbook freely; type a source (seed packet, observation) in the Local data tab; rows can also be typed there directly."""
import sys,os,csv,datetime
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
from gp_common import *
MODE=sys.argv[1]; IN,OUT=[os.path.abspath(a) for a in sys.argv[2:4]]
d=connect(); doc=load_doc(d,IN); S=doc.Sheets
PLC=("bags_to_plant","status","planted_date_actual","days_to_harvest_override","harvest_window_days_override","indoor_lead_days_override")
LD_HEAD=["sheet","key","column","value","type","source","recorded","status"]
def save(msg):
    doc.calculateAll(); doc.storeToURL("file://"+OUT,(pv("FilterName","calc8"),)); doc.close(True); print(msg); sys.exit(0)
loc=uno.createUnoStruct("com.sun.star.lang.Locale"); loc.Language="en"; loc.Country="US"; NF=doc.NumberFormats
def fmt(code):
    k=NF.queryKey(code,loc,False); return k if k!=-1 else NF.addNew(code,loc)
DATEF=fmt("YYYY-MM-DD"); EPOCH=datetime.date(1899,12,30)
def isdate(c):
    try: return bool(NF.getByKey(c.NumberFormat).Type & 2)
    except Exception: return False
def rep(c):
    """(type,text) of a non-formula, non-empty cell, else None"""
    if c.Formula.startswith("="): return None
    t=c.Type.value
    if t=="EMPTY": return None
    if t=="TEXT": return ("text",c.String) if c.String!="" else None
    if isdate(c): return ("date",(EPOCH+datetime.timedelta(days=int(c.Value))).isoformat())
    return ("num",repr(float(c.Value)))
def put(c,tv):
    t,v=tv
    if t=="text": c.String=v
    elif t=="date": c.Value=(datetime.date.fromisoformat(v)-EPOCH).days; c.NumberFormat=DATEF
    elif t=="num": c.Value=float(v)
    else: c.clearContents(1|2|4|16)
def tracked():
    """{(sheet,key,column): cell} for every cell that can hold local data; plus the set of existing (sheet,key)"""
    T={}; rows=set()
    for sn in ("Varieties","Market Prices"):
        if not S.hasByName(sn): continue
        sh=S.getByName(sn); H=header_map(sh,4); last=last_row_with(sh,0,5)
        for r in range(5,last+1):
            k=sh.getCellByPosition(0,r-1).String
            if not k: continue
            rows.add((sn,k))
            for nm,(L,i) in H.items():
                if i>0: T[(sn,k,nm)]=sh.getCellByPosition(i,r-1)
    if S.hasByName("Settings"):
        sh=S.getByName("Settings"); sec=""
        for r in range(1,60):
            a=sh.getCellByPosition(0,r-1); b=sh.getCellByPosition(1,r-1); c2=sh.getCellByPosition(2,r-1)
            if a.String and not b.String and not c2.String: sec=a.String.split(" (")[0]; continue
            if not a.String or not sec: continue
            rows.add(("Settings",sec+"|"+a.String))
            for ci in (1,2,3):
                cc=sh.getCellByPosition(ci,r-1)
                if cc.Type.value=="VALUE" or (cc.Type.value=="EMPTY"): T[("Settings",sec+"|"+a.String,"ABCD"[ci])]=cc
    if S.hasByName("Plantings"):
        sh=S.getByName("Plantings"); h=find_header(sh); H=header_map(sh,h); last=last_row_with(sh,0,h+1)
        cols=[(n,H[n][1]) for n in PLC if n in H]
        for r in range(h+1,last+1):
            a=sh.getCellByPosition(0,r-1).String
            if not a: continue
            k="|".join([a,sh.getCellByPosition(H["planting_id"][1],r-1).String,sh.getCellByPosition(H["row_type"][1],r-1).String,sh.getCellByPosition(H["planting_number"][1],r-1).String])
            rows.add(("Plantings",k))
            for n,i in cols: T[("Plantings",k,n)]=sh.getCellByPosition(i,r-1)
    return T,rows
def snapshot():
    T,rows=tracked(); return {k:rep(c) for k,c in T.items() if rep(c)},rows,T
def sheet_or_new(name,after=None,hide=False):
    if S.hasByName(name): return S.getByName(name)
    S.insertNewByName(name,S.Count if after is None else S.getByName(after).RangeAddress.Sheet+1)
    return S.getByName(name)
def read_table(sh,ncols,start=5):
    out=[]; r=start
    while sh.getCellByPosition(0,r-1).String!="" or sh.getCellByPosition(1,r-1).String!="":
        out.append([sh.getCellByPosition(c,r-1).String for c in range(ncols)]); r+=1
        if r>20000: break
    return out
def ld_sheet(): return S.getByName("Local data") if S.hasByName("Local data") else None
def read_ld():
    sh=ld_sheet(); R={}
    if sh is None: return R
    for row in read_table(sh,8): R[(row[0],row[1],row[2])]=dict(value=row[3],type=row[4],source=row[5],recorded=row[6])
    return R
def write_ld(R):
    sh=ld_sheet(); sh.getCellRangeByPosition(0,4,7,2000).clearContents(1|2|4|16)
    for i,(k,v) in enumerate(sorted(R.items())):
        for j,x in enumerate([k[0],k[1],k[2],v["value"],v["type"],v["source"],v["recorded"]]):
            c=sh.getCellByPosition(j,4+i); c.String=str(x)
    csvp=os.path.join(os.path.dirname(OUT),"local_data.csv")
    with open(csvp,"w",newline="") as f:
        w=csv.writer(f); w.writerow(LD_HEAD[:7]); [w.writerow([k[0],k[1],k[2],v["value"],v["type"],v["source"],v["recorded"]]) for k,v in sorted(R.items())]
def read_base():
    if not S.hasByName("Local baseline"): return None
    sh=S.getByName("Local baseline"); 
    if sh.getCellByPosition(0,0).String!="local baseline": return None
    B={}
    for row in read_table(sh,5,3): B[(row[0],row[1],row[2])]=(row[3],row[4])
    return B
def write_base(snap):
    sh=sheet_or_new("Local baseline"); sh.getCellRangeByPosition(0,0,4,60000).clearContents(1|2|4|16)
    sh.getCellByPosition(0,0).String="local baseline"; sh.getCellByPosition(1,0).String="Written by local_data.py at each build: the values as last delivered, so edits you make afterwards can be detected. Do not edit."
    items=sorted(snap.items()); data=tuple((k[0],k[1],k[2],v[0],v[1]) for k,v in items)
    for i,rw in enumerate(data):
        for j,x in enumerate(rw): sh.getCellByPosition(j,2+i).String=str(x)
    sh.IsVisible=False
# ---------------------------------------------------------------- setup
PAIR_BASIC='''Option Explicit
Global gpL As Object
Global gpPrev As Variant
Global gpBusy As Boolean
Global gpR0 As Long
Global gpR1 As Long

Function GPNum(x As Variant) As Double
  If VarType(x) = 8 Then
    GPNum = 0
  ElseIf IsEmpty(x) Then
    GPNum = 0
  Else
    GPNum = CDbl(x)
  End If
End Function

Sub GPSnap(doc As Object)
  Dim sh As Object, cur As Object, r As Long
  sh = doc.Sheets.getByName("Plantings")
  gpR0 = 4
  For r = 0 To 12
    If sh.getCellByPosition(0, r).String = "species_variety" Then gpR0 = r + 1
  Next r
  cur = sh.createCursor()
  cur.gotoEndOfUsedArea(False)
  gpR1 = cur.RangeAddress.EndRow
  gpPrev = sh.getCellRangeByPosition(1, gpR0, 1, gpR1).getDataArray()
End Sub

Sub Init
  Dim doc As Object
  doc = ThisComponent
  If Not doc.Sheets.hasByName("Plantings") Then Exit Sub
  gpBusy = False
  GPSnap(doc)
  gpL = CreateUnoListener("GPL_", "com.sun.star.util.XModifyListener")
  doc.addModifyListener(gpL)
End Sub

Sub GPL_disposing(ev As Object)
End Sub

Sub GPL_modified(ev As Object)
  Dim doc As Object, sh As Object, b As Variant, j As Variant, i As Long, k As Long, n As Long, cnt As Long, p As Long, v As Double
  If gpBusy Then Exit Sub
  gpBusy = True
  On Error GoTo fin
  doc = ev.Source
  sh = doc.Sheets.getByName("Plantings")
  b = sh.getCellRangeByPosition(1, gpR0, 1, gpR1).getDataArray()
  j = sh.getCellRangeByPosition(9, gpR0, 9, gpR1).getDataArray()
  n = UBound(b)
  For i = 0 To n
    v = GPNum(b(i)(0))
    If v > 0 And v <> GPNum(gpPrev(i)(0)) And CStr(j(i)(0)) <> "" Then
      cnt = 0
      p = -1
      For k = 0 To n
        If CStr(j(k)(0)) = CStr(j(i)(0)) Then
          cnt = cnt + 1
          If k <> i Then p = k
        End If
      Next k
      If cnt = 2 And p >= 0 Then
        If GPNum(b(p)(0)) <> v And GPNum(gpPrev(p)(0)) = GPNum(b(p)(0)) Then
          sh.getCellByPosition(1, gpR0 + p).Value = v
        End If
      End If
    End If
  Next i
  gpPrev = sh.getCellRangeByPosition(1, gpR0, 1, gpR1).getDataArray()
fin:
  gpBusy = False
End Sub
'''
def install_macro():
    lc=doc.BasicLibraries
    if not lc.hasByName("GardenPairs"): lc.createLibrary("GardenPairs")
    if not lc.isLibraryLoaded("GardenPairs"): lc.loadLibrary("GardenPairs")
    lib=lc.getByName("GardenPairs")
    if lib.hasByName("Pairs"): lib.removeByName("Pairs")
    lib.insertByName("Pairs",PAIR_BASIC)
    pr=(pv("EventType","Script"),pv("Script","vnd.sun.star.script:GardenPairs.Pairs.Init?language=Basic&location=document"))
    uno.invoke(doc.Events,"replaceByName",("OnLoad",uno.Any("[]com.sun.star.beans.PropertyValue",pr)))
def setup():
    pl=S.getByName("Plantings"); h=find_header(pl); H=header_map(pl,h); last=last_row_with(pl,0,h+1)
    if "planted_date_actual" not in H:
        NC=max(i for _,i in H.values())+1
        for k,nm in enumerate(("status","planted_date_actual")):
            j=NC+k; pl.copyRange(pl.getCellByPosition(j,h-1).CellAddress,pl.getCellRangeByPosition(H["notes"][1],h-1,H["notes"][1],h-1).RangeAddress)
            pl.getCellByPosition(j,h-1).String=nm
            for r in range(h+1,last+1): pl.copyRange(pl.getCellByPosition(j,r-1).CellAddress,pl.getCellRangeByPosition(H["bags_to_plant"][1],h,H["bags_to_plant"][1],h).RangeAddress)
            rg=pl.getCellRangeByPosition(j,h,j,last-1); rg.clearContents(1|2|4|16); rg.CellBackColor=0xE6F2E6; pl.Columns.getByIndex(j).Width=3000
        stc,dc=cn(NC),cn(NC+1)
        pl.getCellRangeByPosition(NC+1,h,NC+1,last-1).NumberFormat=DATEF
        v=pl.getCellRangeByPosition(NC,h,NC,last-1).Validation; v.Type=uno.Enum("com.sun.star.sheet.ValidationType","LIST"); v.ShowErrorMessage=False
        v.setFormula1('"new";"planned";"seeded";"transplanted";"direct-sown";"harvesting";"done"'); pl.getCellRangeByPosition(NC,h,NC,last-1).Validation=v
        for nm in ("start_indoors_date","transplant_date","direct_sow_date"):
            L=H[nm][0]
            for r in range(h+1,last+1):
                c=pl.getCellRangeByName(f"{L}{r}"); f=c.Formula
                if not f.startswith("="): continue
                o=f[1:]; c.Formula=f'=IF(${dc}{r}<>"";IF(({o})<>"";${dc}{r};"");{o})'
        # documentation
        co=S.getByName("Columns"); rm=S.getByName("Read me"); cend=last_row_with(co,0,5)
        for i,vals in enumerate([("status","input","Optional tracker: new / planned / seeded (sown indoors) / transplanted / direct-sown (sown in the bag) / harvesting / done. Rows with a status are recorded on the Local data tab and kept across rebuilds.","text","Far right of Plantings (green)."),
                                 ("planted_date_actual","input","Date you actually planted this row. It replaces the calculated start-indoors / transplant / direct-sow date for that row, so the emergence, harvest and charts follow reality.","date","Far right of Plantings (green).")]):
            co.copyRange(co.getCellByPosition(0,cend+i).CellAddress,co.getCellRangeByPosition(0,cend-1,4,cend-1).RangeAddress)
            for j,x in enumerate(vals): co.getCellByPosition(j,cend+i).String=x
        end=last_row_with(rm,0,1); src=[i for i in range(0,200) if rm.getCellByPosition(0,i).String.startswith("FARMERS-MARKET PLACEHOLDERS")]
        if src:
            for a,b2 in ((src[0]+1,end+2),(src[0]+2,end+3)): rm.copyRange(rm.getCellRangeByName(f"A{b2}").CellAddress,rm.getCellRangeByName(f"A{a}").RangeAddress)
            rm.getCellRangeByName(f"A{end+2}").String="LOCAL DATA, IN-GROUND PLANTINGS AND PAIR AUTO-BALANCE"
            rm.getCellRangeByName(f"A{end+3}").String=("The Local data tab holds values you researched or observed (seed-packet figures, local observations, actual planting dates) and re-applies them on every build, so a rebuild or a regenerated default never overwrites them. "
              "Edit Varieties, Market Prices, Settings or the Plantings inputs normally: the next build records what you changed since the last build on Local data (add the source in its source column); you can also type rows there directly "
              "(sheet, key = variety / setting / planting key, column, value). Mark plantings that are in the ground with status and planted_date_actual (green columns at the far right of Plantings). "
              "Pair auto-balance: entering a bags_to_plant above 0 on a start-indoors or transplant row (or any change to a positive number) sets the other row of the pair to the same number. It needs macros enabled for this file "
              "(Tools > Options > Security > Macro Security > Medium, then Enable Macros when opening, or put the folder in Trusted Locations); without macros the pair_check column still flags unbalanced pairs. Zeroing a row does not zero its partner.")
    ld=sheet_or_new("Local data",after="Settings")
    if ld.getCellByPosition(0,3).String!="sheet":
        ld.getCellByPosition(0,0).String="Local data: your researched / observed values (kept across rebuilds)"; ld.getCellByPosition(0,0).CharWeight=150; ld.getCellByPosition(0,0).CharHeight=14
        ld.getCellByPosition(0,1).String=("Each row is re-applied to its cell on every build and wins over regenerated defaults. Values you change in the workbook are added here automatically at the next build (source = 'edited in workbook': replace it with the packet / observation). "
          "You can type rows here directly. sheet: Varieties | Market Prices | Settings | Plantings. key: variety name; Settings = section|label; Plantings = species_variety|planting_id|row_type|planting_number. column: the column header (Settings: B, C or D). type: num | date (YYYY-MM-DD) | text. status is filled in by the build.")
        for j,x in enumerate(LD_HEAD): c=ld.getCellByPosition(j,3); c.String=x; c.CellBackColor=0x2F6B3F; c.CharColor=0xFFFFFF; c.CharWeight=150
        for j,w in enumerate((3200,9000,5200,3500,1800,9000,2600,6000)): ld.Columns.getByIndex(j).Width=w
        ld.getCellRangeByPosition(0,4,7,400).CellBackColor=0xE6F2E6
        ld.getCellRangeByPosition(7,4,7,400).CellBackColor=-1
    if not S.hasByName("Local baseline"):
        b=sheet_or_new("Local baseline"); b.IsVisible=False
    # restore from the sidecar csv when the tab is empty
    if not read_ld():
        cp=os.path.join(os.path.dirname(IN),"local_data.csv")
        if os.path.exists(cp):
            R={}
            for row in csv.DictReader(open(cp)): R[(row["sheet"],row["key"],row["column"])]=dict(value=row["value"],type=row["type"],source=row["source"],recorded=row["recorded"])
            if R: write_ld(R); print("restored",len(R),"local rows from",cp)
    install_macro()
    save("local data tab, in-ground columns and pair macro in place")
# ---------------------------------------------------------------- capture / apply
if MODE=="setup": setup()
if not ld_sheet(): sys.exit("Run local_data.py setup first.")
if MODE=="capture":
    base=read_base(); cur,rows,_=snapshot()
    if base is None: save("no baseline yet (first build): nothing to capture; the baseline will be written by this build")
    R=read_ld(); today=datetime.date.today().isoformat(); n=0
    for k in set(base)|set(cur):
        if base.get(k)==cur.get(k): continue
        if k not in cur and (k[0],k[1]) not in rows: continue
        tv=cur.get(k) or ("empty",""); n+=1
        old=R.get(k,{}); R[k]=dict(value=tv[1],type=tv[0],source=old.get("source") or "edited in workbook (add the source: packet / observation)",recorded=today)
    write_ld(R); save(f"captured {n} edited value(s) onto the Local data tab")
if MODE=="apply":
    R=read_ld(); T,rows=tracked(); sh=ld_sheet(); today=datetime.date.today().isoformat(); n=nf=0
    for i,(k,v) in enumerate(sorted(R.items())):
        c=T.get(k)
        if c is None: st="NOT FOUND: no such cell in this workbook"; nf+=1
        else:
            want=(v["type"],v["value"]) if v["type"]!="empty" else None
            have=rep(c)
            if want==have or (want is None and have is None): st="ok"
            else:
                put(c,(v["type"],v["value"])); st="restored (was %s)"%(have[1] if have else "empty"); n+=1
        sh.getCellByPosition(7,4+i).String=st
    doc.calculateAll(); snap,_,_=snapshot(); write_base(snap)
    save(f"applied local data: {len(R)} row(s), {n} restored, {nf} not found; baseline of {len(snap)} cells saved")
sys.exit("MODE must be setup, capture or apply")
