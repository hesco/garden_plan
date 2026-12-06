#!/usr/bin/env python3
"""Split the single Plan sheet into
   Varieties  - one row per crop: everything that is a fact about the crop (single source of truth), and
   Plantings  - the planner (the old Plan sheet, renamed): one row per planting step, whose crop facts are
                lookups into Varieties; the winter/cold-soil model stays here, where the planting dates are.
Safe to re-run: a workbook that already has a Varieties sheet is copied through unchanged.
usage: split_varieties.py IN.ods OUT.ods"""
import sys,os,re,collections
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from gp_common import *
IN,OUT=[os.path.abspath(a) for a in sys.argv[1:3]]
d=connect(); doc=load_doc(d,IN); S=doc.Sheets
if S.hasByName("Varieties"):
    doc.storeToURL("file://"+OUT,(pv("FilterName","calc8"),)); doc.close(True); print("already split; copied"); sys.exit(0)
pl=S.getByName("Plan"); HDR=find_header(pl); H=header_map(pl,HDR); LAST=last_row_with(pl,0,HDR+1)
EM=" — "
VCOLS=["annual_perennial","planting_depth_in","bag_size_min_gal","bag_size_preferred_gal","root_depth_in","spacing_in","thin_to_in",
       "plants_per_bag","days_to_germinate","days_to_harvest","harvest_window_days","indoor_lead_days","winter_slowdown_applies",
       "harvest_type","cold_hardy_to_F","bolt_risk_temp_F","heat_tolerance_F","sun_hours_needed","sun_fit_6hr","needs_push_into_sun",
       "est_yield_lb_per_plant","food_crop","date_confidence"]
OVR=["days_to_harvest","harvest_window_days","indoor_lead_days"]          # may differ planting by planting -> per-row override
miss=[c for c in VCOLS+["species_variety","row_type","notes","counts_in_budget"] if c not in H]
if miss: sys.exit(f"Plan is missing expected columns: {miss}")
ncol=max(i for _,i in H.values())+1
data=pl.getCellRangeByPosition(0,HDR,ncol-1,LAST-1).DataArray      # rows HDR+1..LAST
col={c:H[c][1] for c in H}
def crop_of(s): return s.split(EM)[0] if EM in s else s
rows=[(HDR+1+k,r) for k,r in enumerate(data)]
by=collections.OrderedDict()
for rn,r in rows:
    if r[0]!="": by.setdefault(crop_of(r[0]),[]).append((rn,r))
def mode(vals):
    c=collections.Counter(vals); 
    if not c: return ""
    top=max(c.values()); return sorted((v for v,n in c.items() if n==top),key=lambda v:(isinstance(v,str),v))[0]
var={}; ovr=collections.defaultdict(dict)       # ovr[row][colname]=value
problems=[]
for crop,rs in by.items():
    v={}
    for c in VCOLS:
        vals=[r[col[c]] for _,r in rs]
        if c=="winter_slowdown_applies": vals=[r[col[c]] for _,r in rs if r[col["row_type"]]!="start indoors" and r[col[c]] not in ("","n/a")]
        elif c=="indoor_lead_days": vals=[r[col[c]] for _,r in rs if r[col["row_type"]] in("start indoors","transplant") and r[col[c]] not in ("",0,0.0)]
        v[c]=mode(vals)
        if c not in OVR and c!="indoor_lead_days" and len(set(vals))>1: problems.append((crop,c,sorted(set(map(str,vals)))))
    var[crop]=v
    for rn,r in rs:
        for c in ("days_to_harvest","harvest_window_days"):
            if r[col[c]]!=v[c]: ovr[rn][c]=r[col[c]]
        lead=r[col["indoor_lead_days"]]; rt=r[col["row_type"]]
        exp=v["indoor_lead_days"] if rt in("start indoors","transplant") else 0
        if lead!=exp and not (lead in("",0,0.0) and exp in("",0,0.0)): ovr[rn]["indoor_lead_days"]=lead
        ws=r[col["winter_slowdown_applies"]]
        want="n/a" if rt=="start indoors" else v["winter_slowdown_applies"]
        if ws!=want and not (ws in("","n/a") and want in("","n/a")): problems.append((crop,"winter_slowdown_applies row "+str(rn),(ws,want)))
if problems: sys.exit("Cannot split without losing data; conflicts: "+repr(problems[:8]))
crops=sorted(var,key=lambda s:s.lower()); nV=len(crops)
# ---------- Varieties sheet
pos=list(S.ElementNames).index("Plan")
S.insertNewByName("Varieties",pos); vs=S.getByName("Varieties")
def cp(dst_sheet,src_sheet,sc,sr,dc,dr):
    dst_sheet.copyRange(dst_sheet.getCellByPosition(dc,dr).CellAddress,src_sheet.getCellRangeByPosition(sc,sr,sc,sr).RangeAddress)
VCAP=400                                   # lookup range reaches row 400 so you can append varieties
heads=["variety"]+VCOLS+["plantings","bags_enabled"]
srcc=[0]+[col[c] for c in VCOLS]+[col["counts_in_budget"],col["counts_in_budget"]]
for j,(hname,sc) in enumerate(zip(heads,srcc)):
    cp(vs,pl,sc,HDR-1,j,3); vs.getCellByPosition(j,3).String=hname
    for k in range(nV): cp(vs,pl,sc,HDR,j,4+k)
    vs.Columns.getByIndex(j).Width=pl.Columns.getByIndex(sc).Width
vs.Columns.getByIndex(0).Width=max(pl.Columns.getByIndex(0).Width*0.75,9000)
arr=[]
for crop in crops: arr.append(tuple([crop]+[var[crop][c] for c in VCOLS]))
vs.getCellRangeByPosition(0,4,len(VCOLS),4+nV-1).DataArray=tuple(arr)
for k,crop in enumerate(crops):
    r=5+k; kcol=cn(0)
vs.getCellByPosition(0,0).String="Varieties: one row per crop (single source of truth for everything about the crop itself)"
vs.getCellByPosition(0,1).String=("Edit crop facts HERE, once. The Plantings tab looks them up by crop name (the text before the dash in its species_variety). "
    "Timing that depends on the planting (anchor, offset, bags, season) and the cold-soil / short-day model live on Plantings.")
vs.getCellByPosition(0,2).String="Blue text = an input you can change. Black text = a formula. To add a variety, type a new row below the last one (the lookups reach row %d)."%VCAP
vs.getCellByPosition(0,0).CharWeight=150; vs.getCellByPosition(0,0).CharHeight=14
# ---------- Plantings: new helper/override columns at the far right, then lookups
last_hdr=ncol-1; KL=ncol; newc=["variety"]+[c+"_override" for c in OVR]
for k,nm in enumerate(newc):
    j=KL+k; cp(pl,pl,col["notes"],HDR-1,j,HDR-1); pl.getCellByPosition(j,HDR-1).String=nm
    srcd=col["counts_in_budget"] if k==0 else col["spacing_in"]
    for r in range(HDR+1,LAST+1): cp(pl,pl,srcd,HDR,j,r-1)
    pl.Columns.getByIndex(j).Width=4200 if k else 5500
pl.Columns.getByIndex(KL).Width=6500
pl.getCellRangeByPosition(KL+1,HDR,KL+len(OVR),LAST-1).clearContents(23)   # copyRange also copied the template cells' values; keep only the formats
kcl=cn(KL)
for r in range(HDR+1,LAST+1):
    pl.getCellByPosition(KL,r-1).Formula=f'=IF($A{r}="";"";IFERROR(LEFT($A{r};FIND("{EM}";$A{r})-1);$A{r}))'
    for c,v in ovr.get(r,{}).items():
        cell=pl.getCellByPosition(KL+1+OVR.index(c),r-1)
        if isinstance(v,str): cell.String=v
        else: cell.Value=v
vcol=lambda c: cn(1+VCOLS.index(c))
E_=H["row_type"][0]
for c in VCOLS:
    L,i=H[c]; vr=f"$Varieties.${vcol(c)}$5:${vcol(c)}${VCAP}"; mt=f"MATCH(${kcl}{{r}};$Varieties.$A$5:$A${VCAP};0)"
    for r in range(HDR+1,LAST+1):
        lk=f"INDEX({vr};{mt.format(r=r)})"
        base=f'IF({lk}="";"";{lk})'
        if c in OVR:
            o=f"{cn(KL+1+OVR.index(c))}{r}"
            if c=="indoor_lead_days": base=f'IF(OR(${E_}{r}="start indoors";${E_}{r}="transplant");IF({lk}="";0;{lk});0)'
            base=f'IF({o}<>"";{o};{base})'
        elif c=="winter_slowdown_applies": base=f'IF(${E_}{r}="start indoors";"n/a";{base})'
        pl.getCellByPosition(i,r-1).Formula=f'=IF($A{r}="";"";{base})'
    pl.getCellRangeByPosition(i,HDR,i,LAST-1).CharColor=-1
# Varieties bookkeeping columns
jp=1+len(VCOLS); bg=H["bags_to_plant"][0]
for k in range(nV):
    r=5+k
    vs.getCellByPosition(jp,4+k).Formula=f'=COUNTIF($Plan.${kcl}${HDR+1}:${kcl}$427;$A{r})'
    vs.getCellByPosition(jp+1,4+k).Formula=f'=SUMIFS($Plan.${bg}${HDR+1}:${bg}$427;$Plan.${kcl}${HDR+1}:${kcl}$427;$A{r};$Plan.${E_}${HDR+1}:${E_}$427;"<>start indoors")'
vs.getCellRangeByPosition(jp,4,jp+1,4+nV-1).CharColor=-1
# ---------- documentation: Columns tab, Read me, wording
co=S.getByName("Columns"); rm=S.getByName("Read me")
cend=last_row_with(co,0,5)
names={co.getCellByPosition(0,i).String:i for i in range(4,cend)}
for c in VCOLS:
    if c in names:
        i=names[c]; co.getCellByPosition(1,i).String="lookup from Varieties"+(" (override per planting)" if c in OVR else "")
        co.getCellByPosition(4,i).String=("Edit on the Varieties tab. "+(f"A planting that differs from the crop default can set {c}_override. " if c in OVR else "")+co.getCellByPosition(4,i).String)
def addrow(i,vals):
    co.copyRange(co.getCellByPosition(0,i).CellAddress,co.getCellRangeByPosition(0,cend-1,4,cend-1).RangeAddress)
    for j,v in enumerate(vals): co.getCellByPosition(j,i).String=v
n=cend
for vals in [("variety","formula","The crop name: the text of species_variety before the dash. It is the key into the Varieties tab.","text","Add a crop on Varieties first; a planting whose crop is missing there shows #N/A."),
             ("days_to_harvest_override","input (optional)","Use only when this planting's days_to_harvest differs from the crop default on Varieties (e.g. a slower season).","days","Blank = use the Varieties value."),
             ("harvest_window_days_override","input (optional)","Use only when this planting's harvest window differs from the crop default.","days","Blank = use the Varieties value."),
             ("indoor_lead_days_override","input (optional)","Use only when this planting's indoor lead time differs from the crop default (0 = bought starts).","days","Blank = use the Varieties value.")]:
    addrow(n,vals); n+=1
n+=1; addrow(n,("VARIETIES TAB","","Columns on the Varieties tab: variety (key), then the lookup fields defined above, plus:","","")); n+=1
for vals in [("plantings","formula","Number of planting rows (all steps, enabled or not) that use this crop.","count",""),("bags_enabled","formula","Bags currently enabled for this crop (seed rows of seed/starts pairs are not double counted).","bags","")]:
    addrow(n,vals); n+=1
co.getCellByPosition(0,0).String="Column guide: Plantings and Varieties tabs"
co.getCellByPosition(0,1).String="Every column on the Plantings tab (the planner) and the extra columns on the Varieties tab (the crop database): what it means, whether you edit it, and units."
hdr_src=[i for i in range(0,140) if rm.getCellByPosition(0,i).String.startswith("WINTER SLOWDOWN")]
end=last_row_with(rm,0,1)
def rcp(src,dst): rm.copyRange(rm.getCellRangeByName(dst).CellAddress,rm.getCellRangeByName(src).RangeAddress)
if hdr_src: rcp(f"A{hdr_src[0]+1}",f"A{end+2}"); rcp(f"A{hdr_src[0]+2}",f"A{end+3}")
rm.getCellRangeByName(f"A{end+2}").String="VARIETIES AND PLANTINGS (2026-11-29)"
rm.getCellRangeByName(f"A{end+3}").String=("The old Plan tab is now two tabs. VARIETIES holds one row per crop: spacing, bag sizes, days to germinate and harvest, hardiness, sun, yield per plant. Edit a crop's facts there once. "
 "PLANTINGS (the planner, formerly Plan) has one row per planting step: crop, row type, anchor and offset, bags_to_plant, plus the cold-soil and short-day model, which needs the planting date and so lives here. "
 "Plantings looks the crop's facts up from Varieties (black text). If one planting needs a different days_to_harvest, harvest_window_days or indoor_lead_days than its crop's default, type it in the matching *_override column at the far right of Plantings.")
# wording: Plan -> Plantings in text cells (not formulas)
def reword(t):
    t=t.replace("Plan's","Plantings'")
    return re.sub(r"(?<!formerly )(?<!Garden )\bPlan\b(?! horizon)","Plantings",t)
for sn in ("Read me","Columns","Settings","Weekly","Budget"):
    sh=S.getByName(sn); ue=used_end(sh)
    for r in range(0,ue[1]+1):
        for c in range(0,ue[0]+1):
            cell=sh.getCellByPosition(c,r); ty=cell.Type.value
            if ty=="TEXT" and "Plan" in cell.String:
                t=reword(cell.String)
                if t!=cell.String: cell.String=t
            elif ty=="FORMULA" and re.search(r'"[^"]*\bPlan\b',cell.Formula):      # text inside a formula, e.g. "see Plan, calendar_key..."
                f=cell.Formula; f2=re.sub(r'"[^"]*"',lambda m:reword(m.group(0)),f)
                if f2!=f: cell.Formula=f2
pl.Name="Plantings"
doc.calculateAll()
doc.storeToURL("file://"+OUT,(pv("FilterName","calc8"),)); doc.close(True)
print(f"split: {nV} varieties; Plantings rows {HDR+1}-{LAST}; per-planting overrides: {sum(len(v) for v in ovr.values())} cells on {len(ovr)} rows")
