#!/usr/bin/env python3
"""Cover page + table of contents (2 pages) for the report.
usage: python3 build_front.py IN.ods OUT.pdf SECTIONS.json
SECTIONS.json = {"sections":[{"title","desc","page"}...], "varieties":[{"crop","page"}...], "total":N}"""
import sys,os,re,json,html,datetime
import pandas as pd
IN,OUT,SEC=sys.argv[1],os.path.abspath(sys.argv[2]),json.load(open(sys.argv[3]))
e=html.escape
now=datetime.datetime.now().astimezone()
SHEET='Plantings' if 'Plantings' in pd.ExcelFile(IN,engine='odf').sheet_names else 'Plan'
raw=pd.read_excel(IN,engine='odf',sheet_name=SHEET,header=None)
h=int(raw.index[raw.iloc[:,0]=='species_variety'][0])
p=pd.read_excel(IN,engine='odf',sheet_name=SHEET,header=h); p=p[p.species_variety.notna()].copy()
p['crop']=p.species_variety.str.split(' — ').str[0]
on=p[p.bags_to_plant>0]
plant=on[on.row_type!="start indoors"]           # indoor-start seed rows are counted with their transplant row
allpl=p[p.row_type!="start indoors"]
def dt(v):
    try: return pd.Timestamp(v).strftime("%b %d, %Y")
    except Exception: return "n/a"
anch={}
try:
    s=pd.read_excel(IN,engine='odf',sheet_name='Settings',header=None)
    for _,r in s.iterrows():
        if re.match(r"^(NOW|LSF|FFF)\d\d$",str(r[0])): anch[str(r[0])]=dt(r[1])
except Exception: pass
mism=int(p.pair_check.astype(str).str.startswith("MISMATCH").sum()) if "pair_check" in p else 0
facts=[("Varieties with plantings enabled",f"{on.crop.nunique()}"),
       ("Plantings enabled",f"{len(plant)} of {len(allpl)} in the plan (the rest are recommendations)"),
       ("Bag-plantings enabled (bags x plantings)",f"{plant.bags_to_plant.sum():g}"),
       ("Anticipated harvest, enabled plantings",f"{on.est_total_yield_lb.sum():,.0f} lb"),
       ("Planting actions span",f"{dt(on.action_date.min())} to {dt(on.action_date.max())}" if len(on) else "n/a"),
       ("Last harvest window ends",dt(on.harvest_window_end.max()) if len(on) else "n/a")]
if "est_value_retail_usd" in p.columns:
    ch3=[("wholesale","price_wholesale_per_lb","est_value_wholesale_usd"),("retail","price_retail_per_lb","est_value_retail_usd"),("farmers market","price_farmers_market_per_lb","est_value_farmers_market_usd")]
    tl=float(on.est_total_yield_lb.fillna(0).sum()) or 1.0
    facts.append(("Projected harvest value: wholesale / retail / farmers market"," / ".join(f"${pd.to_numeric(on[v],errors='coerce').sum():,.0f}" for _,_,v in ch3)))
    if "price_farmers_market_basis" in p.columns:
        _phv=float(pd.to_numeric(on.loc[on.price_farmers_market_basis=="placeholder","est_value_farmers_market_usd"],errors='coerce').sum())
        try:
            _st=pd.read_excel(IN,engine='odf',sheet_name='Market Prices',header=3)
            _r=_st.iloc[0:2,[i for i,c in enumerate(_st.columns) if str(c)=="value"][0]].astype(float).tolist()
            facts.append(("Farmers-market value that is PLACEHOLDER",f"${_phv:,.0f} of the farmers-market total, extrapolated as {_r[0]:.2f} x wholesale (mean of {int(_r[1])} crops with real data)"))
        except Exception: facts.append(("Farmers-market value that is PLACEHOLDER",f"${_phv:,.0f} of the farmers-market total (extrapolated from wholesale)"))
    facts.append(("Share of harvest (lb) with a market price"," / ".join(f"{float(on.est_total_yield_lb[pd.to_numeric(on[pc],errors='coerce')>0].sum())/tl:.0%}" for _,pc,_ in ch3)))
YEAR=int(os.environ.get("GARDEN_PLAN_YEAR","2027")); yy=lambda y:"%02d"%(y%100)
if anch: facts+= [(f"Plan start / last spring frost {YEAR}",f"{anch.get('NOW'+yy(YEAR-1),'')} / {anch.get('LSF'+yy(YEAR),'')}"),
                  (f"First fall frost {YEAR} / last spring frost {YEAR+1}",f"{anch.get('FFF'+yy(YEAR),'')} / {anch.get('LSF'+yy(YEAR+1),'')}")]
warn=f"<div class='warn'>Heads-up: {mism} Plan rows are flagged MISMATCH in pair_check: an indoor-start seed row and its transplant row have different bag counts.</div>" if mism else ""
src=os.path.basename(IN); mt=datetime.datetime.fromtimestamp(os.path.getmtime(IN)).astimezone()
fr="".join(f"<tr><th>{e(k)}</th><td>{e(v)}</td></tr>" for k,v in facts)
cover=f"""<section class='page cover'><div class='band'></div>
<div class='kick'>USDA zone 8b &middot; grow-bag garden</div><h1>{YEAR} Grow-Bag<br>Garden Plan</h1>
<div class='sub'>Planting schedule, budget and variety guide</div>
<div class='gen'><b>Report generated</b> {now.strftime('%A, %B %d, %Y at %H:%M %Z')}<br><b>Source workbook</b> {e(src)} (last saved {mt.strftime('%Y-%m-%d %H:%M')})</div>
<h3>At a glance</h3><table class='kv'>{fr}</table>{warn}
<div class='foot'>Dates include the winter model (cold-soil germination and short-day growth delay). Yields and agronomic values are generalized zone 8b estimates, not seed-packet data.
Plantings with bags_to_plant = 0 are recommendations only and are not counted above. Dollar values use the Market Prices tab (Atlanta terminal wholesale, USDA retail ads, regional farmers-market proxy); crops with no price count as $0, so compare channels with the share-priced line in mind.</div></section>"""
rows="".join(f"<tr><td class='t'>{e(s['title'])}<div class='d'>{e(s['desc'])}</div></td><td class='dots'></td><td class='pg'>{s['page']}</td></tr>" for s in SEC["sections"])
vs=SEC["varieties"]; k=(len(vs)+2)//3
cols="".join("<ul>"+"".join(f"<li><span>{e(v['crop'])}</span><b>{v['page']}</b></li>" for v in vs[i*k:(i+1)*k])+"</ul>" for i in range(3))
toc=f"""<section class='page'><div class='hd'><h1>Contents</h1></div>
<table class='toc'>{rows}</table><h3 style='margin-top:20px'>Varieties (Appendix A)</h3><div class='vcols'>{cols}</div></section>"""
CSS="""@page{size:Letter;margin:0}*{box-sizing:border-box}body{margin:0;font-family:'Helvetica Neue',Arial,sans-serif;color:#1d2b22}
.page{width:8.5in;height:11in;padding:.9in 1in;page-break-after:always;position:relative;overflow:hidden}
.cover .band{position:absolute;left:0;top:0;width:100%;height:.55in;background:#2f6b3f}.cover .kick{margin-top:1.1in;font-size:12px;letter-spacing:.14em;text-transform:uppercase;color:#6b7a70}
h1{font-size:44px;line-height:1.05;margin:10px 0 8px;color:#1d4d2b}.sub{font-size:16px;color:#44544a;margin-bottom:.45in}
.gen{font-size:12px;line-height:1.7;border-left:4px solid #2f6b3f;padding:4px 0 4px 12px;margin-bottom:.4in}.gen b{display:inline-block;width:130px;color:#44544a}
h3{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:#2f6b3f;margin:0 0 6px}.kv{border-collapse:collapse;width:100%;font-size:12.5px}
.kv th{text-align:left;font-weight:600;color:#44544a;padding:5px 12px 5px 0;border-bottom:1px solid #e1e7e2;width:55%}.kv td{padding:5px 0;border-bottom:1px solid #e1e7e2}
.warn{margin-top:16px;background:#fff4d6;border-left:4px solid #d99a00;padding:8px 10px;font-size:11px}
.foot{position:absolute;left:1in;right:1in;bottom:.7in;font-size:9.5px;color:#6b7a70;line-height:1.5;border-top:1px solid #cfd8d1;padding-top:8px}
.hd{border-bottom:2px solid #2f6b3f;margin-bottom:16px}.hd h1{font-size:30px;margin:0 0 6px}
.toc{width:100%;border-collapse:collapse}.toc td{padding:8px 0;border-bottom:1px solid #e1e7e2;vertical-align:top}.toc .t{font-size:14px;font-weight:600;color:#1d4d2b;width:78%}
.toc .d{font-size:10.5px;font-weight:400;color:#5b6a60;margin-top:2px}.toc .pg{text-align:right;font-size:14px;font-weight:600}.toc .dots{border-bottom:1px dotted #aab4ac}
.vcols{display:flex;gap:22px;font-size:10px}.vcols ul{list-style:none;margin:0;padding:0;flex:1}.vcols li{display:flex;justify-content:space-between;border-bottom:1px dotted #cfd8d1;padding:2.5px 0}.vcols b{font-weight:600}"""
tmp=OUT+".html"; open(tmp,"w").write(f"<!doctype html><meta charset='utf-8'><style>{CSS}</style><body>{cover}{toc}")
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(); pg=b.new_page(); pg.goto("file://"+tmp); pg.wait_for_timeout(300)
    pg.pdf(path=OUT,width="8.5in",height="11in",print_background=True,margin={"top":"0","bottom":"0","left":"0","right":"0"}); b.close()
os.remove(tmp); print("front pages: 2")
