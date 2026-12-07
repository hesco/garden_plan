#!/usr/bin/env python3
"""Add a 'Market Prices' tab (local wholesale / retail / farmers-market prices, kept apart from the biology on Varieties)
and use it to project dollar values:
  Plantings: price_*_per_lb lookups and est_value_*_usd for each planting (far-right columns)
  Budget:    a 'Projected harvest value' block and three weekly value columns next to projected_harvest_lb
The prices are seeded from market_prices_seed.json (researched 2026-11-29, with source and date for every figure).
Safe to re-run: a workbook that already has the tab is copied through unchanged; after that the workbook is the master and you edit prices in it.
usage: add_market_prices.py IN.ods OUT.ods"""
import sys,os,json,re
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
from gp_common import *
IN,OUT=[os.path.abspath(a) for a in sys.argv[1:3]]
d=connect(); doc=load_doc(d,IN); S=doc.Sheets
def save(msg):
    doc.calculateAll(); doc.storeToURL("file://"+OUT,(pv("FilterName","calc8"),)); doc.close(True); print(msg); sys.exit(0)
if S.hasByName("Market Prices"): save("Market Prices tab already present; copied")
if not S.hasByName("Varieties"): sys.exit("This workbook has no Varieties tab: it predates the Varieties/Plantings layout, which is no longer supported. Make a current one with `garden sheet build`.")
seed=json.load(open(os.path.join(HERE,"market_prices_seed.json")))
pl=S.getByName("Plantings"); HDR=find_header(pl); H=header_map(pl,HDR); LAST=last_row_with(pl,0,HDR+1)
vs=S.getByName("Varieties"); nV=last_row_with(vs,0,5)-4
keys=[vs.getCellByPosition(0,4+k).String for k in range(nV)]
unknown=[k for k in seed["prices"] if k not in keys]
if unknown: print("WARNING: seed prices for crops not on Varieties (skipped):",unknown)
loc=uno.createUnoStruct("com.sun.star.lang.Locale"); loc.Language="en"; loc.Country="US"
NF=doc.NumberFormats
def fmt(code):
    k=NF.queryKey(code,loc,False); return k if k!=-1 else NF.addNew(code,loc)
USD=fmt('"$"#,##0.00'); USD0=fmt('"$"#,##0'); USDH=fmt('"$"#,##0.00;-"$"#,##0.00;;@'); LB=fmt('0.00')
def cp(dst,src,sc,sr,dc,dr): dst.copyRange(dst.getCellByPosition(dc,dr).CellAddress,src.getCellRangeByPosition(sc,sr,sc,sr).RangeAddress)
# ---------------- Market Prices sheet
mp=S.insertNewByName("Market Prices",list(S.ElementNames).index("Varieties")+1); mp=S.getByName("Market Prices")
cols=["variety"]
for ch in ("wholesale","retail","farmers_market"): cols+= [f"{ch}_price_usd",f"{ch}_unit_lb",f"{ch}_usd_per_lb",f"{ch}_source"]
cols.append("price_notes")
hv=vs.getCellRangeByName("A4").Value   # style donors on Varieties: header A4, blue input B5, black formula (plantings col)
VH=header_map(vs,4); inp=VH["spacing_in"][1]; frm=VH["plantings"][1]
for j,nm in enumerate(cols):
    cp(mp,vs,0 if j==0 else 1,3,j,3); mp.getCellByPosition(j,3).String=nm
    isf=nm.endswith("_usd_per_lb"); src=frm if isf else (0 if j==0 else inp)
    for k in range(nV): cp(mp,vs,src,4,j,4+k)
    mp.getCellRangeByPosition(j,4,j,4+nV-1).clearContents(23)
    mp.Columns.getByIndex(j).Width=12000 if j==0 else (2800 if not nm.endswith(("_source","_notes")) else 9000)
mp.Columns.getByIndex(0).Width=9500
for k,key in enumerate(keys):
    r=5+k; mp.getCellByPosition(0,k+4).String=key
    for ci,(ch,tag) in enumerate((("wholesale","w"),("retail","r"),("farmers_market","f"))):
        c0=1+ci*4; e=seed["prices"].get(key,{}).get(tag)
        if e: mp.getCellByPosition(c0,k+4).Value=e[0]; mp.getCellByPosition(c0+1,k+4).Value=e[1]; mp.getCellByPosition(c0+3,k+4).String=e[2]
        mp.getCellByPosition(c0+2,k+4).Formula=f'=IF(OR({cn(c0)}{r}="";{cn(c0+1)}{r}="");"";{cn(c0)}{r}/{cn(c0+1)}{r})'
        mp.getCellRangeByPosition(c0,k+4,c0,k+4).NumberFormat=USD; mp.getCellRangeByPosition(c0+1,k+4,c0+1,k+4).NumberFormat=LB; mp.getCellRangeByPosition(c0+2,k+4,c0+2,k+4).NumberFormat=USD
    n=seed["notes"].get(key)
    if n: mp.getCellByPosition(13,k+4).String=n
mp.getCellByPosition(0,0).String="Market Prices: local wholesale, retail and farmers-market prices, one row per crop (kept apart from the biology on Varieties)"
mp.getCellByPosition(0,0).CharWeight=150; mp.getCellByPosition(0,0).CharHeight=14
S_=seed["sources"]
mp.getCellByPosition(0,1).String=("Researched "+seed["as_of"]+". Wholesale: "+S_["wholesale"]+" Retail: "+S_["retail"]+" Farmers market: "+S_["farmers_market"])
mp.getCellByPosition(0,2).String=("Blue = a price you can overwrite with what you really see locally (price per sale unit, and the pounds in that unit); black = formula. Unit weights marked 'assumed' in the source text are estimates. "
  "Blank = no listing found. A crop with no price counts as $0 in the projected values. Rows are keyed to the Varieties tab; add a row here when you add a variety (lookups reach row 400).")
# ---------------- Plantings: price lookups + value columns
NC=max(i for _,i in H.values())+1
newc=[f"price_{c}_per_lb" for c in ("wholesale","retail","farmers_market")]+[f"est_value_{c}_usd" for c in ("wholesale","retail","farmers_market")]
Ck=H["est_total_yield_lb"][0]; KL=H["variety"][0]; PRC={}
for k,nm in enumerate(newc):
    j=NC+k; cp(pl,pl,H["notes"][1],HDR-1,j,HDR-1); pl.getCellByPosition(j,HDR-1).String=nm
    for r in range(HDR+1,LAST+1): cp(pl,pl,H["est_total_yield_lb"][1],HDR,j,r-1)
    pl.Columns.getByIndex(j).Width=3600
    PRC[nm]=cn(j)
for r in range(HDR+1,LAST+1):
    for k,ch in enumerate(("wholesale","retail","farmers_market")):
        pc=PRC[f"price_{ch}_per_lb"]; src=cn(3+4*k)       # per-lb column on Market Prices: D, H, L
        pl.getCellRangeByName(f"{pc}{r}").Formula=(f'=IF($A{r}="";"";IFERROR(N(INDEX($\'Market Prices\'.${src}$5:${src}$400;MATCH(${KL}{r};$\'Market Prices\'.$A$5:$A$400;0)));0))')
        pl.getCellRangeByName(f"{PRC[f'est_value_{ch}_usd']}{r}").Formula=f'=IF(OR($A{r}="";${Ck}{r}="");"";ROUND(${Ck}{r}*{pc}{r};2))'
for nm in newc[:3]: pl.getCellRangeByName(f"{PRC[nm]}{HDR+1}:{PRC[nm]}{LAST}").NumberFormat=USDH
for nm in newc[3:]: pl.getCellRangeByName(f"{PRC[nm]}{HDR+1}:{PRC[nm]}{LAST}").NumberFormat=USD
# ---------------- Budget: value block + weekly value columns
bu=S.getByName("Budget"); BW=find_row(bu,0,"week_start") or 21
charts=[bu.DrawPage.getByIndex(i) for i in range(bu.DrawPage.Count)]
before=[(c.Position.X,c.Position.Y) for c in charts]
INS=8; bu.Rows.insertByIndex(BW-2,INS)      # block goes just above the 'Weekly view' title row
BW+=INS
bu.Columns.insertByIndex(12,3)
hdr=BW; lastw=last_row_with(bu,0,BW)
for k,ch in enumerate(("wholesale","retail","farmers_market")):
    j=12+k; cp(bu,bu,11,hdr-1,j,hdr-1); bu.getCellByPosition(j,hdr-1).String=f"projected_value_{ch}_usd"
    bu.Columns.getByIndex(j).Width=2741
    pc=PRC[f"price_{ch}_per_lb"]
    for r in range(hdr+1,lastw+1):
        cp(bu,bu,11,r-1,j,r-1)
        f=bu.getCellByPosition(11,r-1).Formula
        f2=f.replace("*$Plantings.$AZ$5:$AZ$427);1)",f"*$Plantings.$AZ$5:$AZ$427*$Plantings.${pc}$5:${pc}$427);2)")
        if f2==f: sys.exit("Budget weekly formula not in the expected shape; cannot add value columns.")
        bu.getCellByPosition(j,r-1).Formula=f2
    bu.getCellRangeByPosition(j,hdr,j,lastw-1).NumberFormat=USD0
# make sure the charts sit right of the new columns
edge=sum(bu.Columns.getByIndex(i).Width for i in range(0,15))
for c in charts:
    if c.Position.X<edge:
        pt=uno.createUnoStruct("com.sun.star.awt.Point"); pt.X=edge; pt.Y=c.Position.Y; c.setPosition(pt)
# value block (rows BW-INS-1 ... ): header, value, cost, net, unpriced lb, note
r0=BW-INS-2   # 0-based index of the first inserted row
R=lambda i: r0+1+i
for i in range(0,INS):
    for j in range(0,4): cp(bu,bu,min(j,1),17,j,r0+i)          # style of the info rows above (A18:B18)
    for j in range(0,4): bu.getCellByPosition(j,r0+i).clearContents(23)
for j in range(0,4): cp(bu,bu,min(j,6),4,j,r0)                  # header look from the bag table header row
tot=[f"SUM($Plantings.${PRC[f'est_value_{c}_usd']}$5:${PRC[f'est_value_{c}_usd']}$427)" for c in ("wholesale","retail","farmers_market")]
bu.getCellRangeByName(f"A{R(0)}").String="Projected harvest value (US$)"
for j,t in enumerate(("wholesale","retail","farmers_market")): bu.getCellByPosition(1+j,r0).String=t
bu.getCellRangeByName(f"A{R(1)}").String="Value of enabled plantings"
bu.getCellRangeByName(f"A{R(2)}").String="Bag + soil cost (table above)"
bu.getCellRangeByName(f"A{R(3)}").String="Value minus bag + soil cost"
bu.getCellRangeByName(f"A{R(4)}").String="Harvest with no price (lb), counts as $0"
bu.getCellRangeByName(f"A{R(5)}").String="Share of harvest (lb) that has a price"
bu.getCellRangeByName(f"A{R(6)}").String="Value = pounds x USD/lb from the Market Prices tab (wholesale: Atlanta terminal; retail: USDA ads; farmers market: regional proxy). A crop with no price counts as $0."
for j,c in enumerate(("wholesale","retail","farmers_market")):
    L=cn(1+j); pc=PRC[f"price_{c}_per_lb"]
    bu.getCellRangeByName(f"{L}{R(1)}").Formula="="+tot[j]
    bu.getCellRangeByName(f"{L}{R(2)}").Formula="=$G$13"
    bu.getCellRangeByName(f"{L}{R(3)}").Formula=f"={L}{R(1)}-{L}{R(2)}"
    bu.getCellRangeByName(f"{L}{R(4)}").Formula=f"=SUMIFS($Plantings.${Ck}$5:${Ck}$427;$Plantings.${pc}$5:${pc}$427;0)"
    bu.getCellRangeByName(f"{L}{R(1)}:{L}{R(3)}").NumberFormat=USD0
    bu.getCellRangeByName(f"{L}{R(5)}").Formula=f"=IF($B$18=0;\"\";1-{L}{R(4)}/SUM($Plantings.${Ck}$5:${Ck}$427))"
    bu.getCellRangeByName(f"{L}{R(4)}").NumberFormat=fmt('#,##0.0'); bu.getCellRangeByName(f"{L}{R(5)}").NumberFormat=fmt('0%')
# ---------------- documentation
co=S.getByName("Columns"); rm=S.getByName("Read me"); cend=last_row_with(co,0,5)
def addrow(i,vals):
    co.copyRange(co.getCellByPosition(0,i).CellAddress,co.getCellRangeByPosition(0,cend-1,4,cend-1).RangeAddress)
    for j,v in enumerate(vals): co.getCellByPosition(j,i).String=v
n=cend
for vals in [("price_wholesale_per_lb / price_retail_per_lb / price_farmers_market_per_lb","formula","USD per pound for this planting's crop, looked up on Market Prices (0 when the crop has no price).","US$ per lb","Far right of Plantings."),
             ("est_value_wholesale_usd / est_value_retail_usd / est_value_farmers_market_usd","formula","est_total_yield_lb x the matching price per lb.","US$","Blank for seed rows of seed/starts pairs, which carry no yield.")]:
    addrow(n,vals); n+=1
n+=1; addrow(n,("MARKET PRICES TAB","","One row per crop, keyed to Varieties. For each of wholesale, retail and farmers_market: <channel>_price_usd and <channel>_unit_lb (blue inputs: price per sale unit and the pounds in it), <channel>_usd_per_lb (formula), <channel>_source (where the figure came from and its date).","US$ / lb","price_notes explains gaps. Unit weights marked 'assumed' are estimates.")); n+=1
end=last_row_with(rm,0,1)
hdr_src=[i for i in range(0,140) if rm.getCellByPosition(0,i).String.startswith("WINTER SLOWDOWN")]
def rcp(src,dst): rm.copyRange(rm.getCellRangeByName(dst).CellAddress,rm.getCellRangeByName(src).RangeAddress)
if hdr_src: rcp(f"A{hdr_src[0]+1}",f"A{end+2}"); rcp(f"A{hdr_src[0]+2}",f"A{end+3}")
rm.getCellRangeByName(f"A{end+2}").String="MARKET PRICES AND DOLLAR PROJECTIONS ("+seed["as_of"]+")"
rm.getCellRangeByName(f"A{end+3}").String=("The Market Prices tab holds local wholesale, retail and farmers-market prices per crop, apart from the biology on Varieties. Wholesale is the USDA Atlanta terminal market report (2026-10-22); retail is the USDA weekly retail ad report (Southeast average where given); "
 "no Atlanta farmers-market series is published, so that column uses South Carolina and Kentucky market surveys as a proxy. Specialty crops with no listing are blank. Replace any blue price with what you actually see. "
 "Plantings multiplies each planting's yield by the price (est_value_*_usd); Budget shows the totals beside your bag and soil cost, and a weekly value for each channel; each variety page in the report shows its own value. A crop with no price counts as $0.")
save(f"Market Prices: {nV} crops, {sum(len(v) for v in seed['prices'].values())} channel prices; Plantings value columns {newc[0]}..{newc[-1]}; Budget block rows {R(0)}-{R(6)}")
