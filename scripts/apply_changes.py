"""Apply the pair-check, left-hand column, chart-title and doc fixes to a garden_plan .ods in place.
usage: python3 apply_changes.py IN.ods OUT.ods   (needs a soffice listener; port from env GARDEN_UNO_PORT, default 2002)"""
import uno,sys,zipfile,re,shutil,os
from com.sun.star.beans import PropertyValue
from com.sun.star.table import CellRangeAddress
IN,OUT=[os.path.abspath(a) for a in sys.argv[1:3]]
TMP=OUT+".tmp.ods"
from gp_common import *
d=connect()
doc=load_doc(d,IN)
S=doc.Sheets; pl=plan_sheet(S); bu=S.getByName("Budget"); co=S.getByName("Columns"); rm=S.getByName("Read me"); wk=S.getByName("Weekly")
def col(sh,h,row=3):
    for i in range(80):
        if sh.getCellByPosition(i,row).String==h: return cn(i),i
    raise KeyError(h)
def cp(sh,src,dst): sh.copyRange(sh.getCellRangeByName(dst).CellAddress, sh.getCellRangeByName(src).RangeAddress)
FORMULA=uno.Enum("com.sun.star.sheet.ConditionOperator","FORMULA")
def setcf(rng,entries):
    cf=rng.ConditionalFormat; cf.clear()
    for f,s in entries: cf.addNew((pv("Operator",FORMULA),pv("Formula1",f),pv("StyleName",s)))
    rng.ConditionalFormat=cf
if any(pl.getCellByPosition(i,3).String=="bag_size_min_pref_gal" for i in range(80)):
    # already applied: just write a copy so the pipeline is re-runnable
    doc.storeToURL("file://"+OUT,(pv("FilterName","calc8"),)); doc.close(True); print("already applied; copied"); sys.exit(0)
HDR=find_row(pl,0,"species_variety") or 4
assert HDR==4, f"Plan header expected on row 4, found on row {HDR}; the scripts assume data starts on row 5"
LAST=last_row_with(pl,0,first_row=5)        # last Plan data row, detected
FMT=max(429,used_end(pl)[1]+1)               # rows covered by formats/conditional formats
print("Plan data rows 5 to",LAST)

# 1. pair_check on BOTH rows of a pair (shared helper, also used when plantings are added)
pc,_=col(pl,"pair_check")
set_pair_check(pl,LAST)
cnt=f'COUNTIFS(${pc}$5:${pc}${FMT};"MISMATCH*";$E$5:$E${FMT};"start indoors")'
pl.getCellRangeByName("A3").Formula=f'=IF({cnt}>0;"ATTENTION: "&{cnt}&" indoor-start pair(s) out of sync. Seed row and starts row need the same bags_to_plant. See the red cells in bags_to_plant and pair_check.";"")'
pl.getCellRangeByName("A3").CharWeight=150; pl.getCellRangeByName("A3").CharColor=0xC00000
TOT=find_row(bu,0,"Total",start=0,stop=40)
BR=(TOT+1) if TOT else 14                    # first blank row under the budget table's Total row
if bu.getCellRangeByName(f"A{BR}").String!="":
    print("WARNING: Budget row",BR,"is not blank; skipping the out-of-sync count there"); BR=None
if BR:
  cp(bu,f"A{BR+1}:C{BR+1}",f"A{BR}")
  bu.getCellRangeByName(f"A{BR}").String="Indoor-start pairs out of sync"
  bu.getCellRangeByName(f"B{BR}").Formula=f'=COUNTIFS($Plan.${pc}$5:${pc}${FMT};"MISMATCH*";$Plan.$E$5:$E${FMT};"start indoors")'
  bu.getCellRangeByName(f"B{BR}").NumberFormat=0
  bu.getCellRangeByName(f"C{BR}").String="Seed and starts rows must match; see pair_check on Plan."
# placeholder CFs (base cells are repaired in the XML pass below)
setcf(pl.getCellRangeByName(f"{pc}5:{pc}{FMT}"),[("1=1","ConditionalStyle_2")])
setcf(pl.getCellRangeByName(f"B5:B{FMT}"),[("1=1","ConditionalStyle_2"),("1=1","ConditionalStyle_1")])
if BR: setcf(bu.getCellRangeByName(f"B{BR}"),[("1=1","ConditionalStyle_2")])

# 2. new columns F (action_date, moved) and G (bag_size_min_pref_gal)
pl.Columns.insertByIndex(5,2)
a,ai=col(pl,"action_date"); mn,_=col(pl,"bag_size_min_gal"); pf,_=col(pl,"bag_size_preferred_gal")
cp(pl,"E4:E"+str(LAST),"G4")                      # formats first
for r_ in range(4,LAST+1): pl.getCellRangeByName(f"G{r_}").String=""
pl.getCellRangeByName("G4").String="bag_size_min_pref_gal"
for r_ in range(5,LAST+1): pl.getCellRangeByName(f"G{r_}").Formula=f'=IF(A{r_}="";"";{mn}{r_}&" / "&{pf}{r_})'
src=CellRangeAddress(); src.Sheet=pl.RangeAddress.Sheet; src.StartColumn=ai; src.EndColumn=ai; src.StartRow=0; src.EndRow=1048575
pl.moveRange(pl.getCellRangeByName("F1").CellAddress,src)
pl.Columns.removeByIndex(ai,1)
pl.Columns.getByIndex(5).Width=pl.Columns.getByIndex(4).Width
pl.Columns.getByIndex(6).Width=3100
pl.getCellRangeByName(f"G5:G{LAST}").HoriJustify=uno.Enum("com.sun.star.table.CellHoriJustify","CENTER")

# 3. Columns tab: action_date + bag_size right after row_type, pair_check text
def crow(name):
    for i in range(0,80):
        if co.getCellByPosition(0,i).String==name: return i
    raise KeyError(name)
rt=crow("row_type"); ar=crow("action_date")
vals=[co.getCellByPosition(j,ar).String for j in range(5)]
co.Rows.removeByIndex(ar,1)
co.Rows.insertByIndex(rt+1,2)
for k in (rt+1,rt+2): cp(co,f"A{rt}:E{rt}",f"A{k+1}")
for j,v in enumerate(vals): co.getCellByPosition(j,rt+1).String=v
co.getCellByPosition(4,rt+1).String=vals[4]+" Sits next to row_type so it is visible on the left."
bs=["bag_size_min_pref_gal","formula","Smallest workable bag / bag size used in the plan, side by side.","text: min / preferred, US gallons","Built from bag_size_min_gal and bag_size_preferred_gal (both still further right). Shown here so the bag is visible at a glance next to the action date."]
for j,v in enumerate(bs): co.getCellByPosition(j,rt+2).String=v
pr=crow("pair_check")
co.getCellByPosition(2,pr).String="Checks that the seed row (start indoors) and the starts row (transplant) of one planting have the same bags_to_plant."
co.getCellByPosition(3,pr).String="ok | MISMATCH: ... | blank"
co.getCellByPosition(4,pr).String="Shown on BOTH rows of a pair, with a message saying which row to change and to what. MISMATCH turns pair_check and the bags_to_plant cell red, and raises a banner in Plan A3 and a count on Budget. Blank for rows with no partner (bought nursery starts, direct sow)."

# 4. Read me / Weekly text
for i in range(0,60):
    s=rm.getCellByPosition(0,i).String
    if s.startswith("For an indoor-started planting, set bags_to_plant"):
        rm.getCellByPosition(0,i).String="For an indoor-started planting, set bags_to_plant on BOTH its seed row and its starts row; you cannot transplant seed that was never started. If they differ, pair_check on both rows says MISMATCH with the number to use, bags_to_plant turns red, Plan A3 shows a banner, and Budget shows a count of pairs out of sync."
    if s.startswith("Plan: one row per planting") and "bag_size_min_pref_gal" not in s:
        rm.getCellByPosition(0,i).String=s+" action_date and bag_size_min_pref_gal sit right after row_type."
    if s.startswith("Weekly: counts of seeds started") and "plant_propagules" not in s:
        rm.getCellByPosition(0,i).String=s+" plant_propagules = slips, cuttings, crowns, tubers or cloves (row_type 'plant ...')."
# the WINTER SLOWDOWN heading was overwritten by a duplicate 'CHANGES FROM YOUR LIST' in earlier versions
hits=[i for i in range(60) if rm.getCellByPosition(0,i).String=="CHANGES FROM YOUR LIST"]
if len(hits)==2: rm.getCellByPosition(0,hits[1]).String="WINTER SLOWDOWN (added 2026-11-28)"
w2=wk.getCellRangeByName("A2")
if "plant_propagules" not in w2.String:
    w2.String=w2.String+" plant_propagules counts plantings of slips, cuttings, crowns, tubers and cloves (row_type 'plant slips/cuttings/crowns/tubers'), as opposed to seeds and transplants."

# 5. chart titles and axis labels (charts identified top-to-bottom on the Budget sheet)
TITLES=[("Bags in use by week","bags in use (count)"),("Food crops in harvest by week","plantings in harvest (count)"),("Projected harvest by week","pounds per week (lb)")]
objs=[]
for nm in bu.Charts.ElementNames:
    for k in range(bu.DrawPage.Count):
        sp=bu.DrawPage.getByIndex(k)
        if sp.PersistName==nm: objs.append((sp.Position.Y,sp.Position.X,nm))
if len(objs)!=len(TITLES): print("WARNING: found",len(objs),"charts on Budget, expected",len(TITLES),"- titling in top-to-bottom order")
for (y,x,nm),(t,yl) in zip(sorted(objs),TITLES):
    cd=bu.Charts.getByName(nm).EmbeddedObject
    cd.HasMainTitle=True; cd.Title.String=t
    dg=cd.Diagram; dg.HasXAxisTitle=True; dg.XAxisTitle.String="week start (Monday)"; dg.HasYAxisTitle=True; dg.YAxisTitle.String=yl
newpc,_=col(pl,"pair_check")
doc.calculateAll()
doc.storeToURL("file://"+TMP,(pv("FilterName","calc8"),))
doc.close(True)

# 6. XML pass: give the new conditional formats the right base cell and formulas
zin=zipfile.ZipFile(TMP); x=zin.read("content.xml").decode()
def cond(style,val,base): return f'<calcext:condition calcext:apply-style-name="{style}" calcext:value="{val}" calcext:base-cell-address="{base}"/>'
def fix(target,base,conds):
    global x
    pat=re.compile(r'(<calcext:conditional-format calcext:target-range-address="'+re.escape(target)+r'">)(.*?)(</calcext:conditional-format>)',re.S)
    assert pat.search(x),target
    x=pat.sub(lambda m:m.group(1)+"".join(cond(st,v,base) for st,v in conds)+m.group(3),x,count=1)
mis=f'formula-is(LEFT([.${newpc}5];8)=&quot;MISMATCH&quot;)'
gray='formula-is(AND([.$B5]&lt;&gt;&quot;&quot;;[.$B5]=0))'
fix(f"Plan.B5:Plan.B{FMT}","Plan.B5",[("ConditionalStyle_2",mis),("ConditionalStyle_1",gray)])
fix(f"Plan.{newpc}5:Plan.{newpc}{FMT}",f"Plan.{newpc}5",[("ConditionalStyle_2",mis),("ConditionalStyle_1",gray)])
if BR: fix(f"Budget.B{BR}:Budget.B{BR}",f"Budget.B{BR}",[("ConditionalStyle_2",f'formula-is([.$B{BR}]&gt;0)')])
zout=zipfile.ZipFile(OUT,"w")
for it in zin.infolist():
    data=zin.read(it.filename)
    if it.filename=="content.xml": data=x.encode()
    zout.writestr(it,data,compress_type=it.compress_type)
zout.close(); zin.close(); os.remove(TMP)
print("saved",OUT,"pair_check col",newpc)
