#!/usr/bin/env python3
"""Farmers-market PLACEHOLDER prices + soil-gallon revenue.
 * Market Prices: where a crop has a wholesale price but no farmers-market price, a placeholder is extrapolated as
     (average farmers-market / wholesale price ratio) x wholesale_usd_per_lb.
   The average uses ONLY crops that have real market data for both (placeholders are never fed back into it; crops that are
   priced 'as' another crop, e.g. tree collards, are skipped so nothing is counted twice).
   Placeholders live in their own columns, are labelled PLACEHOLDER, and are shown in orange italics.
 * Plantings: price_farmers_market_per_lb now uses the placeholder when needed; new far-right columns
   price_farmers_market_basis ('market' / 'placeholder') and soil_gal (bags x preferred bag gallons).
 * Budget: rows for the placeholder share of farmers-market value and for revenue per gallon of soil.
Safe to re-run (skips when already applied).   usage: add_fm_placeholder.py IN.ods OUT.ods"""
import sys,os
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
from gp_common import *
IN,OUT=[os.path.abspath(a) for a in sys.argv[1:3]]
d=connect(); doc=load_doc(d,IN); S=doc.Sheets
def save(msg):
    doc.calculateAll(); doc.storeToURL("file://"+OUT,(pv("FilterName","calc8"),)); doc.close(True); print(msg); sys.exit(0)
if not S.hasByName("Market Prices"): sys.exit("Run add_market_prices.py first.")
mp=S.getByName("Market Prices"); MH=header_map(mp,4)
if "farmers_market_effective_usd_per_lb" in MH: save("farmers-market placeholders already present; copied")
nV=last_row_with(mp,0,5)-4
loc=uno.createUnoStruct("com.sun.star.lang.Locale"); loc.Language="en"; loc.Country="US"; NF=doc.NumberFormats
def fmt(code):
    k=NF.queryKey(code,loc,False); return k if k!=-1 else NF.addNew(code,loc)
USD=fmt('"$"#,##0.00'); USD0=fmt('"$"#,##0'); USDH=fmt('"$"#,##0.00;-"$"#,##0.00;;@'); RAT=fmt('0.00')
def cp(dst,src,sc,sr,dc,dr): dst.copyRange(dst.getCellByPosition(dc,dr).CellAddress,src.getCellRangeByPosition(sc,sr,sc,sr).RangeAddress)
ORANGE=0xC55A11
cols=[("farmers_market_to_wholesale_ratio",RAT),("farmers_market_PLACEHOLDER_usd_per_lb",USD),("farmers_market_basis",0),("farmers_market_effective_usd_per_lb",USD)]
c0=max(i for _,i in MH.values())+1+1            # leave one empty column after price_notes
L=lambda i: i if isinstance(i,str) else cn(i)
cW,cS,cF,cWS=MH["wholesale_usd_per_lb"][0],MH["wholesale_source"][0],MH["farmers_market_usd_per_lb"][0],MH["wholesale_source"][0]
for j,(nm,nf) in enumerate(cols):
    jj=c0+j; cp(mp,mp,MH["farmers_market_usd_per_lb"][1],3,jj,3); mp.getCellByPosition(jj,3).String=nm
    for k in range(nV): cp(mp,mp,MH["farmers_market_usd_per_lb"][1],4,jj,4+k)
    mp.getCellRangeByPosition(jj,4,jj,4+nV-1).clearContents(23)
    mp.Columns.getByIndex(jj).Width=3800 if nm!="farmers_market_basis" else 7500
cR,cP,cB,cE=[L(c0+j) for j in range(4)]
SC=L(c0+5)                                   # stats block two columns further right
mp.getCellByPosition(c0+5,3).String="placeholder_ratio_stats"; cp(mp,mp,MH["farmers_market_usd_per_lb"][1],3,c0+6,3); mp.getCellByPosition(c0+6,3).String="value"
cp(mp,mp,MH["farmers_market_usd_per_lb"][1],3,c0+5,3); mp.getCellByPosition(c0+5,3).String="placeholder_ratio_stats"
mp.Columns.getByIndex(c0+5).Width=9000; mp.Columns.getByIndex(c0+6).Width=3000
lab=["average farmers-market / wholesale ratio (used for placeholders)","crops in that average (real data for both, no duplicates)","median ratio (for reference only)","lowest ratio","highest ratio"]
fn=["AVERAGE","COUNT","MEDIAN","MIN","MAX"]; AVG=f"${L(c0+6)}$5"
for i,(t,f) in enumerate(zip(lab,fn)):
    mp.getCellByPosition(c0+5,4+i).String=t
    mp.getCellByPosition(c0+6,4+i).Formula=f"={f}({cR}5:{cR}400)"
    mp.getCellByPosition(c0+6,4+i).NumberFormat=(0 if f=="COUNT" else RAT)
for k in range(nV):
    r=5+k
    mp.getCellRangeByName(f"{cR}{r}").Formula=f'=IF(AND(ISNUMBER({L(cF)}{r});ISNUMBER({L(cW)}{r});ISERROR(SEARCH("priced as";{L(cS)}{r})));{L(cF)}{r}/{L(cW)}{r};"")'
    mp.getCellRangeByName(f"{cP}{r}").Formula=f'=IF(AND(NOT(ISNUMBER({L(cF)}{r}));ISNUMBER({L(cW)}{r});ISNUMBER({AVG}));ROUND({AVG}*{L(cW)}{r};2);"")'
    mp.getCellRangeByName(f"{cB}{r}").Formula=f'=IF(ISNUMBER({L(cF)}{r});"market data";IF(ISNUMBER({cP}{r});"PLACEHOLDER: "&TEXT({AVG};"0.00")&" x wholesale $"&TEXT({L(cW)}{r};"0.00")&"/lb";""))'
    mp.getCellRangeByName(f"{cE}{r}").Formula=f'=IF(ISNUMBER({L(cF)}{r});{L(cF)}{r};IF(ISNUMBER({cP}{r});{cP}{r};""))'
    mp.getCellRangeByName(f"{cB}{r}").NumberFormat=0
ph=mp.getCellRangeByPosition(c0+1,3,c0+1,4+nV-1); ph.CharColor=ORANGE; ph.CharPosture=uno.Enum("com.sun.star.awt.FontSlant","ITALIC")
mp.getCellRangeByPosition(c0+2,4,c0+2,4+nV-1).CharColor=ORANGE
t3=mp.getCellByPosition(0,2); t3.String=t3.String+(" PLACEHOLDERS: where a crop has a wholesale price but no farmers-market price, the farmers_market_PLACEHOLDER column (orange italics) = the average "
  "farmers-market/wholesale ratio (right-hand block) x wholesale price. The average uses only crops with real data for both, never placeholders. farmers_market_effective_usd_per_lb is what the rest of the workbook uses.")
# ---------------- Plantings
pl=S.getByName("Plantings"); HDR=find_header(pl); H=header_map(pl,HDR); LAST=last_row_with(pl,0,HDR+1)
NC=max(i for _,i in H.values())+1; KL=H["variety"][0]
for r in range(HDR+1,LAST+1):
    c=pl.getCellRangeByName(f"{H['price_farmers_market_per_lb'][0]}{r}"); f=c.Formula
    f2=f.replace(f"$'Market Prices'.${L(cF)}$5:${L(cF)}$400",f"$'Market Prices'.${cE}$5:${cE}$400")
    if f2==f: sys.exit("price_farmers_market_per_lb formula not in the expected shape")
    c.Formula=f2
newc=["price_farmers_market_basis","soil_gal"]
for k,nm in enumerate(newc):
    j=NC+k; cp(pl,pl,H["notes"][1],HDR-1,j,HDR-1); pl.getCellByPosition(j,HDR-1).String=nm
    for r in range(HDR+1,LAST+1): cp(pl,pl,H["est_total_yield_lb"][1],HDR,j,r-1)
    pl.getCellRangeByPosition(j,HDR,j,LAST-1).clearContents(23); pl.Columns.getByIndex(j).Width=3600
bas,sg=cn(NC),cn(NC+1); Bc,Vc,AVc=H["bags_to_plant"][0],H["bag_size_preferred_gal"][0],H["counts_in_budget"][0]
for r in range(HDR+1,LAST+1):
    ix=f"INDEX($'Market Prices'.${cB}$5:${cB}$400;MATCH(${KL}{r};$'Market Prices'.$A$5:$A$400;0))"
    pl.getCellRangeByName(f"{bas}{r}").Formula=f'=IF($A{r}="";"";IFERROR(IF(LEFT({ix};11)="PLACEHOLDER";"placeholder";IF({ix}<>"";"market";""));""))'
    pl.getCellRangeByName(f"{sg}{r}").Formula=f'=IF(OR($A{r}="";N(${AVc}{r})<>1;N(${Bc}{r})<=0);"";N(${Bc}{r})*N(${Vc}{r}))'
pl.getCellRangeByName(f"{sg}{HDR+1}:{sg}{LAST}").NumberFormat=fmt('#,##0.0')
# ---------------- Budget rows
bu=S.getByName("Budget"); vr=find_row(bu,0,"Value of enabled plantings")
if not vr: sys.exit("Budget value block not found (run add_market_prices.py first)")
bu.Rows.insertByIndex(vr,2)
for i in (1,2):
    for j in range(0,4): cp(bu,bu,j,vr-1,j,vr-1+i)
    for j in range(0,4): bu.getCellByPosition(j,vr-1+i).clearContents(23)
vF=H["est_value_farmers_market_usd"][0]
bu.getCellRangeByName(f"A{vr+1}").String="   of which farmers-market PLACEHOLDER value"
bu.getCellRangeByName(f"D{vr+1}").Formula=f'=SUMIFS($Plantings.${vF}$5:${vF}$427;$Plantings.${bas}$5:${bas}$427;"placeholder")'
bu.getCellRangeByName(f"D{vr+1}").NumberFormat=USD0; bu.getCellRangeByName(f"A{vr+1}:D{vr+1}").CharColor=ORANGE
bu.getCellRangeByName(f"A{vr+2}").String="Revenue per gallon of soil (US$/gal)"
for j,ch in enumerate(("wholesale","retail","farmers_market")):
    col=cn(1+j); v=H[f"est_value_{ch}_usd"][0]
    bu.getCellRangeByName(f"{col}{vr+2}").Formula=f'=IF(SUM($Plantings.${sg}$5:${sg}$427)=0;"";SUMIFS($Plantings.${v}$5:${v}$427;$Plantings.${sg}$5:${sg}$427;">0")/SUM($Plantings.${sg}$5:${sg}$427))'
    bu.getCellRangeByName(f"{col}{vr+2}").NumberFormat=USD
nr=find_row(bu,0,"Value = pounds x")
if nr: c=bu.getCellRangeByName(f"A{nr}"); c.String=c.String+" Farmers-market values marked PLACEHOLDER are extrapolated from wholesale (average farmers-market/wholesale ratio) where no farmers-market price was found. Soil gallons = bags x preferred bag size."
# ---------------- documentation
co=S.getByName("Columns"); rm=S.getByName("Read me"); cend=last_row_with(co,0,5); n=cend
def addrow(i,vals):
    co.copyRange(co.getCellByPosition(0,i).CellAddress,co.getCellRangeByPosition(0,cend-1,4,cend-1).RangeAddress)
    for j,v in enumerate(vals): co.getCellByPosition(j,i).String=v
n+=1
for vals in [("MARKET PRICES: PLACEHOLDER COLUMNS","","Extra columns on Market Prices. farmers_market_to_wholesale_ratio = farmers-market $/lb / wholesale $/lb for crops with real data for both. farmers_market_PLACEHOLDER_usd_per_lb = average ratio x wholesale $/lb, only where no farmers-market price exists. farmers_market_basis says which applies. farmers_market_effective_usd_per_lb is the one used downstream.","ratio / US$ per lb","Placeholders are never included in the average."),
             ("price_farmers_market_basis","formula","'market' (a real, proxy or user price) or 'placeholder' (extrapolated from wholesale) for this planting's crop.","text","Far right of Plantings."),
             ("soil_gal","formula","Soil gallons for this planting: bags_to_plant x bag_size_preferred_gal (blank for seed rows of pairs and for disabled rows).","gallons","Used for revenue per gallon of soil.")]:
    addrow(n,vals); n+=1
end=last_row_with(rm,0,1)
hdr_src=[i for i in range(0,160) if rm.getCellByPosition(0,i).String.startswith("WINTER SLOWDOWN")]
def rcp(src,dst): rm.copyRange(rm.getCellRangeByName(dst).CellAddress,rm.getCellRangeByName(src).RangeAddress)
if hdr_src: rcp(f"A{hdr_src[0]+1}",f"A{end+2}"); rcp(f"A{hdr_src[0]+2}",f"A{end+3}")
rm.getCellRangeByName(f"A{end+2}").String="FARMERS-MARKET PLACEHOLDERS AND REVENUE PER GALLON OF SOIL"
rm.getCellRangeByName(f"A{end+3}").String=("Where a crop has a wholesale price but no farmers-market price, the workbook extrapolates a PLACEHOLDER farmers-market price = the average farmers-market/wholesale ratio x the wholesale price. "
 "The average is taken only over crops with real data for both, so placeholders never feed back into it. Placeholders are marked in orange on Market Prices, flagged 'placeholder' in Plantings, shown as 'est.' on the variety pages and counted separately on the cover and Budget. "
 "Replace them by typing a real farmers-market price on Market Prices. Revenue per gallon of soil = projected value of the enabled plantings / (bags x preferred bag gallons); each planting counts its own gallons, so a bag reused for succession plantings counts each time.")
save(f"placeholders: ratio block at Market Prices {SC}5; Plantings columns {bas},{sg}; Budget rows {vr+1}-{vr+2}")
