"""Plan content edits, scripted so they are repeatable and safe to re-run:
  1. retire the 'Asparagus (from seed)' rows (asparagus is grown from crowns only)
  2. add recommended plantings (all added with bags_to_plant = 0, i.e. disabled): sweet corn, soft-neck garlic,
     and salsa plantings (paste tomato, Anaheim and serrano peppers, slow-bolt summer cilantro, bulb onions)
  3. sort Plan by action_date then species (the order the sheet already used) and refresh pair_check
Works on the original or an already processed workbook (columns are found by header name).
usage: python3 add_plantings.py IN.ods OUT.ods"""
import sys,os
from gp_common import *
IN,OUT=[os.path.abspath(a) for a in sys.argv[1:3]]
d=connect()
doc=load_doc(d,IN)
S=doc.Sheets
if S.hasByName("Varieties"):
    doc.storeToURL("file://"+OUT,(pv("FilterName","calc8"),)); doc.close(True); print("workbook already split into Varieties/Plantings: add new plantings there; nothing added"); sys.exit(0)
pl=S.getByName("Plan"); rm=S.getByName("Read me")
HDR=find_header(pl); H=header_map(pl,HDR); NC=max(i for _,i in H.values())+1
def L(name): return H[name][0]
def last_row(): return last_row_with(pl,0,HDR+1)

# ---------- 1. retire asparagus seed rows ----------
def retire_asparagus():
    n=0
    for r_ in range(last_row(),HDR,-1):
        if pl.getCellRangeByName(f"A{r_}").String.startswith("Asparagus (from seed)"):
            pl.Rows.removeByIndex(r_-1,1); n+=1
    for i in range(0,80):
        c=rm.getCellByPosition(0,i)
        if "Asparagus (seed) and asparagus crowns" in c.String:
            c.String=c.String.replace("Asparagus (seed) and asparagus crowns are separate crops. ","Asparagus is grown from crowns only. ")
    return n
removed=retire_asparagus()

# ---------- 2. new plantings ----------
BASE_SEED="Indoor seed start (tray, not a bag). Paired with its 'starts' row."
BASE_START="Move seedlings into the bag."
CONF="generalized 8b estimate"
SPECS=[
 dict(name="Sweet corn (variety TBD)",key="sweetcorn",kind="direct",template="Okra",annual="annual",
  common=dict(planting_depth_in=1,bag_size_min_gal=15,bag_size_preferred_gal=20,root_depth_in=18,spacing_in=10,thin_to_in=10,plants_per_bag=4,
   days_to_germinate=7,days_to_harvest=75,harvest_window_days=7,harvest_type="one-time",cold_hardy_to_F=32,bolt_risk_temp_F="n/a",heat_tolerance_F=95,
   sun_hours_needed="8+",sun_fit_6hr="marginal",needs_push_into_sun="yes",est_yield_lb_per_plant=0.8,winter_slowdown_applies="yes",succession_interval_days=28),
  note="Wind-pollinated: plant at least three bags side by side as a square block (12+ plants); a lone bag or single row sets poor ears. Sow when soil is above 60F. Heavy feeder: side-dress with compost or fish emulsion at knee height. Pick when silks are brown and kernels squirt milky juice, about 20 days after silking. Expect 1-2 ears per plant; corn earworm is common in the Southeast.",
  plantings=[("LSF27",21,"Spring planting."),("LSF27",49,"Spring succession."),("LSF27",77,"Early summer planting; heat during pollination can reduce kernel set.")]),
 dict(name="Soft-neck garlic (cloves, variety TBD)",key="softneckgarlic",kind="tuber",template="Elephant",annual="annual (perennial bulb)",
  common=dict(planting_depth_in=2,bag_size_min_gal=7,bag_size_preferred_gal=10,root_depth_in=10,spacing_in=4,thin_to_in=4,plants_per_bag=8,
   days_to_germinate=14,harvest_window_days=14,harvest_type="one-time",cold_hardy_to_F=-10,bolt_risk_temp_F="n/a",heat_tolerance_F=95,
   sun_hours_needed="6",sun_fit_6hr="good",needs_push_into_sun="no",est_yield_lb_per_plant=0.17,winter_slowdown_applies="no"),
  note="Soft-neck types (for example Inchelium Red, Silverskin, Creole Red) suit zone 8b better than hard-neck and store longest. Buy certified seed garlic, not supermarket bulbs. Plant cloves pointy end up, 2 in deep, and mulch. Harvest when the lower third to half of the leaves have browned; cure 3-4 weeks in shade.",
  plantings=[("NOW26",0,"Late planting now: fine in 8b but bulbs will be somewhat smaller. Harvest about early July 2027.",dict(days_to_harvest=215)),
             ("FFF27",-30,"Best timing: mid-October planting, harvest about June 2028.",dict(days_to_harvest=235))]),
 dict(name="Tomato (paste/salsa, determinate, variety TBD)",key="tomatosalsa",kind="pair",template="Tomato (indeterminate",annual="tender perennial (grown as annual)",
  common=dict(indoor_lead_days=42,planting_depth_in=0.25,bag_size_min_gal=10,bag_size_preferred_gal=15,root_depth_in=18,spacing_in=24,thin_to_in=24,plants_per_bag=1,
   days_to_germinate=7,days_to_harvest=70,harvest_window_days=30,harvest_type="one-time",cold_hardy_to_F=32,heat_tolerance_F=90,
   sun_hours_needed="8+",sun_fit_6hr="poor",needs_push_into_sun="yes",est_yield_lb_per_plant=9,winter_slowdown_applies="yes",succession_interval_days=21),
  note="Determinate paste types (Roma, Celebrity, Heinz-type) ripen over 3-4 weeks, which suits batch salsa and canning; the two plantings are staggered three weeks apart. Cage, bury the stem deep, and give it the best sun on the pad. Fruit set fails with days above 90F or nights above 75F. For salsa.",
  plantings=[("LSF27",16,"Spring planting, first salsa batch."),("LSF27",37,"Second planting, staggers the ripening.")]),
 dict(name="Pepper, Anaheim (mild chile, variety TBD)",key="pepperanaheim",kind="pair",template="Jalapeno",annual="tender perennial (grown as annual)",
  common=dict(indoor_lead_days=56,planting_depth_in=0.25,bag_size_min_gal=7,bag_size_preferred_gal=10,root_depth_in=18,spacing_in=18,thin_to_in=18,plants_per_bag=1,
   days_to_germinate=10,days_to_harvest=75,harvest_window_days=120,harvest_type="cut-and-come-again",cold_hardy_to_F=32,bolt_risk_temp_F="n/a",heat_tolerance_F=92,
   sun_hours_needed="6-8",sun_fit_6hr="marginal",needs_push_into_sun="yes",est_yield_lb_per_plant=2.5,winter_slowdown_applies="yes"),
  note="Mild, meaty chile for roasted salsa; pick green at ~75 days or leave to ripen red. Needs night temperatures above 55F to set fruit; transplant after the last frost. For salsa.",
  plantings=[("LSF27",21,"Spring planting.")]),
 dict(name="Pepper, serrano (hot, variety TBD)",key="pepperserrano",kind="pair",template="Jalapeno",annual="tender perennial (grown as annual)",
  common=dict(indoor_lead_days=56,planting_depth_in=0.25,bag_size_min_gal=5,bag_size_preferred_gal=7,root_depth_in=18,spacing_in=18,thin_to_in=18,plants_per_bag=1,
   days_to_germinate=10,days_to_harvest=80,harvest_window_days=120,harvest_type="cut-and-come-again",cold_hardy_to_F=32,bolt_risk_temp_F="n/a",heat_tolerance_F=92,
   sun_hours_needed="6-8",sun_fit_6hr="marginal",needs_push_into_sun="yes",est_yield_lb_per_plant=2,winter_slowdown_applies="yes"),
  note="Small, hot, prolific pods; hotter than jalapeno, good in fresh salsa. Needs night temperatures above 55F to set fruit. For salsa.",
  plantings=[("LSF27",21,"Spring planting.")]),
 dict(name="Cilantro (slow-bolt, summer, variety TBD)",key="cilantrosummer",kind="direct",template="Cilantro",annual="annual",
  common=dict(planting_depth_in=0.5,bag_size_min_gal=3,bag_size_preferred_gal=5,root_depth_in=10,spacing_in=3,thin_to_in=3,plants_per_bag=8,
   days_to_germinate=8,days_to_harvest=40,harvest_window_days=21,harvest_type="cut-and-come-again",cold_hardy_to_F=15,bolt_risk_temp_F=80,heat_tolerance_F=90,
   sun_hours_needed="4-6",sun_fit_6hr="good",needs_push_into_sun="no",est_yield_lb_per_plant=0.1,winter_slowdown_applies="yes"),
  note="For salsa season: use slow-bolt types (Santo, Calypso, Leisure) in a bag that gets afternoon shade, sow thickly and cut often. Above ~80F plants bolt within weeks, so expect a short harvest; the regular spring and fall cilantro rows cover the cooler months.",
  plantings=[("LSF27",49,"Late-spring sowing for early-summer salsa.",dict(succession_interval_days=28)),("LSF27",77,"Early-summer sowing; shade the bag.",dict(succession_interval_days=28)),("FFF27",-90,"Late-summer sowing for fall salsa; sow into shaded, moist soil.",dict())]),
 dict(name="Onion, bulb (short-day, variety TBD)",key="onionbulb",kind="pair",template="Jalapeno",annual="annual (biennial)",
  common=dict(indoor_lead_days=56,planting_depth_in=0.25,bag_size_min_gal=5,bag_size_preferred_gal=7,root_depth_in=8,spacing_in=4,thin_to_in=4,plants_per_bag=8,
   days_to_germinate=10,harvest_window_days=21,harvest_type="one-time",cold_hardy_to_F=15,bolt_risk_temp_F="n/a",heat_tolerance_F=95,
   sun_hours_needed="6-8",sun_fit_6hr="marginal",needs_push_into_sun="yes",est_yield_lb_per_plant=0.4,winter_slowdown_applies="yes"),
  note="Use short-day types (Texas Legend, Yellow Granex, Red Creole) at this latitude. Seed indoors about 8 weeks ahead, transplant into the bag and keep evenly watered; stop watering when the tops fall over, then cure 2 weeks. Plant spacing 4 in. For salsa; scallion-type onions are covered by the onion greens rows.",
  plantings=[("LSF27",-35,"Late-winter transplant; harvest in June.",dict(days_to_harvest=120)),("FFF27",-5,"Fall transplant, overwinters and bulbs up in spring; harvest about May 2028.",dict(days_to_harvest=130))]),
]
def find_template(prefix,row_type=None):
    for r_ in range(HDR+1,last_row()+1):
        if pl.getCellRangeByName(f"A{r_}").String.startswith(prefix) and (row_type is None or pl.getCellRangeByName(f"{L('row_type')}{r_}").String==row_type):
            return r_
    raise KeyError(prefix)
def existing(pid,rt):
    for r_ in range(HDR+1,last_row()+1):
        if pl.getCellRangeByName(f"{L('planting_id')}{r_}").String==pid and pl.getCellRangeByName(f"{L('row_type')}{r_}").String==rt: return True
    return False
NUMERIC={"planting_number","succession_interval_days","indoor_lead_days","planting_depth_in","bag_size_min_gal","bag_size_preferred_gal","root_depth_in","spacing_in","thin_to_in","plants_per_bag",
 "days_to_germinate","days_to_harvest","harvest_window_days","cold_hardy_to_F","heat_tolerance_F","est_yield_lb_per_plant","offset_days","bags_to_plant"}
def put(r_,name,val):
    c=pl.getCellRangeByName(f"{L(name)}{r_}")
    if val is None or val=="": c.String=""
    elif name in NUMERIC or isinstance(val,(int,float)): c.Value=float(val)
    else: c.String=str(val)
added=0
nxt=last_row()+1
for sp in SPECS:
    n_all=len(sp["plantings"])
    for k,pdef in enumerate(sp["plantings"]):
        anchor,off,season_note=pdef[:3]; over=pdef[3] if len(pdef)>3 else {}
        method={"direct":"direct","tuber":"tuber","pair":"transplant"}[sp["kind"]]
        pid=f'{sp["key"]}|{anchor}|{off}|{method}'
        steps=[("start indoors","seed"),("transplant","starts")] if sp["kind"]=="pair" else [({"direct":"direct sow","tuber":"plant tubers/cloves"}[sp["kind"]],{"direct":"seed","tuber":"tubers/cloves"}[sp["kind"]])]
        for rt,label in steps:
            if existing(pid,rt): continue
            t=find_template(sp["template"],rt)
            pl.copyRange(pl.getCellRangeByName(f"A{nxt}").CellAddress,pl.getCellRangeByName(f"A{t}:{cn(NC-1)}{t}").RangeAddress)
            vals=dict(sp["common"]); vals.update(over)
            vals.update(species_variety=f'{sp["name"]} — {label}',bags_to_plant=0,annual_perennial=sp["annual"],row_type=rt,planting_number=k+1,planting_id=pid,
                        start_method=method,anchor=anchor,offset_days=off,date_confidence=CONF)
            if "indoor_lead_days" not in vals: vals["indoor_lead_days"]=0
            if "succession_interval_days" not in vals: vals["succession_interval_days"]=""
            if rt=="start indoors": vals["winter_slowdown_applies"]="n/a"
            tail=f' {season_note}'+(f' Planting {k+1} of {n_all}.' if n_all>1 else '')
            tail+=(" "+BASE_SEED) if rt=="start indoors" else ((" "+BASE_START) if sp["kind"]=="pair" else "")
            vals["notes"]=sp["note"]+tail
            vals.setdefault("food_crop","yes")
            for nme,v in vals.items():
                if nme in H: put(nxt,nme,v)
            nxt+=1; added+=1

# ---------- 3. sort (action_date, species) and refresh pair_check ----------
LAST=last_row()
rng=pl.getCellRangeByName(f"A5:{cn(NC-1)}{LAST}")
ad=H["action_date"][1]
sd=rng.createSortDescriptor()
fields=[]
for idx in (ad,0):
    f=uno.createUnoStruct("com.sun.star.table.TableSortField"); f.Field=idx; f.IsAscending=True; f.IsCaseSensitive=False
    f.FieldType=uno.Enum("com.sun.star.table.TableSortFieldType","AUTOMATIC"); fields.append(f)
for p_ in sd:
    if p_.Name=="SortFields": p_.Value=uno.Any("[]com.sun.star.table.TableSortField",tuple(fields))
    if p_.Name=="ContainsHeader": p_.Value=False
    if p_.Name=="IsUserListEnabled": p_.Value=False
rng.sort(sd)
set_pair_check(pl,LAST)
# ---------- Read me ----------
if not any(rm.getCellByPosition(0,i).String.startswith("ADDED PLANTINGS") for i in range(0,120)):
    end=last_row_with(rm,0,1)
    hdr_src=[i for i in range(0,120) if rm.getCellByPosition(0,i).String.startswith("WINTER SLOWDOWN")]
    def cp(src,dst): rm.copyRange(rm.getCellRangeByName(dst).CellAddress,rm.getCellRangeByName(src).RangeAddress)
    if hdr_src:
        cp(f"A{hdr_src[0]+1}",f"A{end+2}"); cp(f"A{hdr_src[0]+2}",f"A{end+3}")
    rm.getCellRangeByName(f"A{end+2}").String="ADDED PLANTINGS (2026-11-29)"
    rm.getCellRangeByName(f"A{end+3}").String=("Sweet corn (3 successions, grow in blocks of 3+ bags), soft-neck garlic (now and Oct 2027), and salsa plantings: paste tomato, Anaheim and serrano peppers, slow-bolt summer cilantro, and bulb onions. "
      "All are added disabled (bags_to_plant = 0); set bags_to_plant on both rows of a seed/starts pair to enable. Agronomic values are generalized zone 8b estimates. Asparagus seed rows were removed; asparagus is grown from crowns only.")
doc.calculateAll()
doc.storeToURL("file://"+OUT,(pv("FilterName","calc8"),)); doc.close(True)
print(f"asparagus seed rows removed: {removed}; rows added: {added}; Plan header row {HDR}, data rows {HDR+1}-{LAST}")
