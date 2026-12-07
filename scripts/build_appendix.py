"""Build the per-variety appendix PDF (one page per variety with bags_to_plant > 0).
usage: python3 build_appendix.py IN.ods OUT.pdf FIRST_APPENDIX_PAGE_NUMBER [OUT_INDEX.json] [IMGDIR]"""
import sys,os,re,json,html,datetime
import pandas as pd
IN,OUT,FIRST=sys.argv[1],os.path.abspath(sys.argv[2]),int(sys.argv[3])
# status shown in Appendix D for enabled rows ('in ground' is the pre-2026-12 value)
PLANTED_LABEL={"seeded":"SEEDED","transplanted":"TRANSPLANTED","direct-sown":"DIRECT-SOWN","harvesting":"HARVESTING",
               "done":"DONE","in ground":"IN GROUND","in-ground":"IN GROUND"}
IDX=sys.argv[4] if len(sys.argv)>4 else None
IMG=os.path.abspath(sys.argv[5]) if len(sys.argv)>5 else None
PH=os.path.abspath(sys.argv[6]) if len(sys.argv)>6 else None
cred=json.load(open(os.path.join(PH,'credits.json'))) if PH and os.path.exists(os.path.join(PH,'credits.json')) else {}
imgs=json.load(open(os.path.join(IMG,"index.json"))) if IMG and os.path.exists(os.path.join(IMG,"index.json")) else {}
# The vendors' own product photos of each variety (#27): written by `garden report build` unless --no-vendor-photos.
_vendor_photo_list = os.environ.get("GARDEN_VENDOR_PHOTOS")
vendor_photos = json.load(open(_vendor_photo_list, encoding="utf-8")) if _vendor_photo_list and os.path.exists(_vendor_photo_list) else {}
SHEET='Plantings' if 'Plantings' in pd.ExcelFile(IN,engine='odf').sheet_names else 'Plan'
_raw=pd.read_excel(IN,engine='odf',sheet_name=SHEET,header=None)
_h=int(_raw.index[_raw.iloc[:,0]=='species_variety'][0])
p=pd.read_excel(IN,engine='odf',sheet_name=SHEET,header=_h)
p=p[p.species_variety.notna()].copy()
p['crop']=p.species_variety.str.split(' — ').str[0]
e=html.escape
def d(v):
    if pd.isna(v): return ""
    try: return pd.Timestamp(v).strftime("%Y-%m-%d")
    except Exception: return str(v)
def n(v,f="{:g}"):
    if pd.isna(v): return ""
    try: return f.format(float(v))
    except Exception: return str(v)
def rng(s,f="{:g}"):
    s=s.dropna()
    if s.empty: return ""
    lo,hi=s.min(),s.max()
    return f.format(lo) if lo==hi else f.format(lo)+" to "+f.format(hi)
def sentences(t): return [x.strip() for x in re.split(r'(?<=[.!?])\s+',str(t)) if x.strip()] if isinstance(t,str) else []
crops=sorted(p[p.bags_to_plant>0].crop.unique())
today=datetime.date.today().isoformat()
STEP={"start indoors":"start seed indoors","transplant":"transplant into bag","direct sow":"direct sow in bag","plant tubers/cloves":"plant tubers/cloves","plant crowns":"plant crowns","plant cuttings":"plant cuttings","plant slips":"plant slips"}
pages=[]; index=[]
try:
    _mp=pd.read_excel(IN,engine='odf',sheet_name='Market Prices',header=3); _mp=_mp[_mp.variety.notna()].set_index('variety')
except Exception: _mp=None
CH=(("wholesale","Wholesale"),("retail","Retail"),("farmers_market","Farmers market"))
def _num(x):
    try: return float(x) if not pd.isna(x) else 0.0
    except Exception: return 0.0
def _d0(v): return '&ndash;' if not v else f'${v:,.0f}'
def src_ph(crop):
    try:
        b=_mp.loc[crop].get("farmers_market_basis"); return str(b).replace("PLACEHOLDER: ","")+" lb; ratio = mean of crops with real data for both"
    except Exception: return "extrapolated from wholesale"
def valueblock(crop,g,on):
    if "est_value_retail_usd" not in g.columns: return "",(0,0,0),False,None
    rows=[]; tot=[]; phf=False; pgal=None
    _ph=("price_farmers_market_basis" in g.columns and str(g["price_farmers_market_basis"].iloc[0])=="placeholder")
    gal=sum(_num(x) for x in on["soil_gal"]) if "soil_gal" in on.columns else 0.0
    for ch,lab in CH:
        pr=_num(g[f"price_{ch}_per_lb"].iloc[0]); von=sum(_num(x) for x in on[f"est_value_{ch}_usd"]); vall=sum(_num(x) for x in g[f"est_value_{ch}_usd"]); tot.append(von)
        src=""
        if _mp is not None and crop in _mp.index:
            s_=_mp.loc[crop].get(f"{ch}_source"); src=str(s_) if isinstance(s_,str) else ""
        if ch=="farmers_market" and _ph and pr>0:
            phf=True; src=(("PLACEHOLDER (not market data): "+src_ph(crop)) if True else "")
            rows.append(f"<tr class='phr'><td>{lab}<br>PLACEHOLDER</td><td class='num'>&asymp; ${pr:,.2f}</td><td class='num'>&asymp; ${von:,.2f}</td><td class='num'>&asymp; ${vall:,.2f}</td><td class='src'>{e(src[:190])}</td></tr>")
        elif pr>0: rows.append(f"<tr><td>{lab}</td><td class='num'>${pr:,.2f}</td><td class='num'>${von:,.2f}</td><td class='num'>${vall:,.2f}</td><td class='src'>{e(src[:150])}</td></tr>")
        else: rows.append(f"<tr><td>{lab}</td><td class='num' colspan='3'>no price found for this crop</td><td class='src'></td></tr>")
    if gal>0:
        pgal=tot[2]/gal
        rows.append(f"<tr><td>Per gallon of soil</td><td class='num' colspan='3'>Farmers-market revenue ${pgal:,.2f} per gallon{' (PLACEHOLDER-based)' if phf else ''}; wholesale ${tot[0]/gal:,.2f}, retail ${tot[1]/gal:,.2f} ({gal:g} soil gal in enabled bags)</td><td class='src'></td></tr>")
    return ("<div class='val'><h3 class='th'>Anticipated value of the harvest (US$, from the Market Prices tab)</h3><table class='pl'><thead><tr><th>Channel</th><th>USD / lb</th><th>Enabled plantings</th><th>If all recommended plantings enabled</th><th>Price source</th></tr></thead><tbody>"+"".join(rows)+"</tbody></table></div>"),tuple(tot),phf,pgal
import re as _re
def _slug(x): return _re.sub(r"[^a-z0-9]+","_",x.lower()).strip("_")[:60]
def _pf(sl,kind):
    for e in ('.jpg','.jpeg','.png'):
        f=os.path.join(PH,sl,kind+e)
        if os.path.exists(f): return f
def vendor_photo_cell(crop):
    """The vendor's photo of this variety as sold, first in the row of photos, with its credit (the vendor's)."""
    photo = (vendor_photos.get(crop) or [None])[0]
    if not photo:
        return None, None
    cell = f"<figure><img src='file://{photo['file']}'><figcaption>As sold ({e(photo['vendor'])})</figcaption></figure>"
    return cell, f"As sold: {photo['credit']}"
def photos(crop):
    cap={"seedling":"Young plant, first true leaves","plant":"Mature plant","edible":"Edible part"}; cells=[]; cr=[]
    vendor_cell, vendor_credit = vendor_photo_cell(crop)
    if vendor_cell:
        cells.append(vendor_cell); cr.append(vendor_credit)
    if not PH and not cells: return ""
    for kind in (("seedling","plant","edible") if PH else ()):
        f=_pf(_slug(crop),kind)
        if f:
            cells.append(f"<figure><img src='file://{f}'><figcaption>{cap[kind]}</figcaption></figure>")
            c=cred.get(f"{_slug(crop)}/{kind}")
            if c: cr.append(f"{cap[kind]}: {c.get('author','')[:40]} ({c.get('license','')})")
    if not cells: return ""
    return "<div class='ph'>"+"".join(cells)+"</div>"+(("<div class='cr'>Photos: "+"; ".join(cr)+"</div>") if cr else "")

_missing=[c for c in crops if PH and not any(_pf(_slug(c),k) for k in ('seedling','plant','edible'))]
if PH and _missing: print('no photos for',len(_missing),'of',len(crops),'varieties, e.g.',[ _slug(c) for c in _missing[:3]],'- expected',os.path.join(PH,'<slug>','seedling.jpg'))
for k,crop in enumerate(crops):
    g=p[p.crop==crop].sort_values(['action_date','row_type']).reset_index(drop=True)
    on=g[g.bags_to_plant>0]; bagrows=on[on.row_type!="start indoors"]
    f=g.iloc[0]
    sets=[set(sentences(t)) for t in g.notes]
    stem=[s for s in sentences(g.notes.iloc[0]) if all(s in x for x in sets)]
    # planting table
    rows=[]
    for _,r in g.iterrows():
        rest=[s for s in sentences(r.notes) if s not in stem]
        rest=[s for s in rest if not s.startswith("Indoor seed start") and not s.startswith("(Merged")]
        rest=[s.replace("Planting ","#").replace(" of ","/") if s.startswith("Planting ") else s for s in rest]
        note=" ".join(rest)
        if r.row_type=="start indoors": note=(note+" Tray, not a bag; pairs with the transplant row.").strip()
        enabled=r.bags_to_plant>0
        delay=(0 if pd.isna(r.cold_germ_extra_days) else r.cold_germ_extra_days)+(0 if pd.isna(r.winter_growth_delay_days) else r.winter_growth_delay_days)
        rows.append(f"<tr class='{'on' if enabled else 'off'}'><td class='st'>{(PLANTED_LABEL.get(str(getattr(r,'status','')).strip().lower(),'ENABLED')) if enabled else 'disabled'}</td><td>{e(STEP.get(r.row_type,r.row_type))}</td><td>{d(r.action_date)}</td><td>{d(r.in_bag_date)}</td><td>{d(r.est_emergence_date)}</td><td>{d(r.first_harvest_date)}</td><td>{d(r.harvest_window_end)}</td><td class='num'>{n(r.bags_to_plant)}</td><td class='num'>{n(r.qty_to_plant)}</td><td class='num'>{n(delay) if delay else ''}</td><td class='num'>{n(r.est_total_yield_lb,'{:.1f}') if r.row_type!='start indoors' else ''}</td><td class='nt'>{e(note)}</td></tr>")
    yl_on=bagrows.est_total_yield_lb.sum(); yl_all=g[g.row_type!='start indoors'].est_total_yield_lb.sum()
    ndis=len(g[(g.bags_to_plant==0)&(g.row_type!='start indoors')])
    sun=f"{f.sun_hours_needed} h/day; fit on 6 h pad: {f.sun_fit_6hr}"+("; needs pushing into the sun" if f.needs_push_into_sun=="yes" else "")
    tmpl=[("Life cycle",f.annual_perennial),("Harvest style",f.harvest_type),("Food crop",f.food_crop),("How it goes in the bag",f.start_method+(f" (indoor lead {rng(g.indoor_lead_days[g.indoor_lead_days>0],'{:g}')} days)" if (g.indoor_lead_days>0).any() else ""))]
    cond=[("Planting depth",n(f.planting_depth_in)+" in"),("Spacing / thin to",f"{n(f.spacing_in)} in / {n(f.thin_to_in)} in"),("Bag size (min / preferred)",f"{n(f.bag_size_min_gal)} / {n(f.bag_size_preferred_gal)} gal"),("Plants per bag",n(f.plants_per_bag)),("Root depth",n(f.root_depth_in)+" in"),("Sun",sun)]
    clim=[("Cold hardy to",n(f.cold_hardy_to_F)+" F"),("Bolt risk above",(n(f.bolt_risk_temp_F)+" F") if not pd.isna(f.bolt_risk_temp_F) and str(f.bolt_risk_temp_F)!="n/a" else "n/a"),("Growth stalls above",(n(f.heat_tolerance_F)+" F") if not pd.isna(f.heat_tolerance_F) and str(f.heat_tolerance_F)!="n/a" else "n/a"),("Winter slowdown applied",", ".join(sorted(set(g.winter_slowdown_applies.dropna().astype(str)))))]
    tim=[("Days to germinate (warm soil)",n(f.days_to_germinate)),("Days to first harvest (normal season)",rng(g.days_to_harvest[g.row_type!='start indoors'] if (g.row_type!='start indoors').any() else g.days_to_harvest)),("Harvest window",rng(g.harvest_window_days[g.row_type!='start indoors'])+" days"),("Yield per plant / per bag",f"{n(f.est_yield_lb_per_plant)} lb / {n(f.est_yield_lb_per_plant*f.plants_per_bag,'{:.1f}')} lb"),("Data confidence",str(f.date_confidence))]
    def box(title,items): return f"<div class='box'><h3>{title}</h3><table class='kv'>"+"".join(f"<tr><th>{e(a)}</th><td>{e(str(b))}</td></tr>" for a,b in items)+"</table></div>"
    vb,vtot,vph,vgal=valueblock(crop,g,on)
    summary=f"{len(bagrows)} bagged planting(s) enabled ({n(bagrows.bags_to_plant.sum())} bag-plantings, est. {yl_on:.1f} lb); {ndis} more recommended planting(s) currently disabled (up to est. {yl_all:.1f} lb if all were enabled)."
    pg=FIRST+k
    pages.append(f"""<section class='page'><div class='inner'>
<div class='hd'><div><div class='kick'>Appendix A &middot; variety {k+1} of {len(crops)}</div><h1>{e(crop)}</h1></div><div class='pn'>Report page {pg}</div></div>
<p class='sum'>{e(summary)}</p>
<div class='grid'>{box('Type and handling',tmpl)}{box('Planting conditions',cond)}{box('Timing and yield',tim)}{box('Climate tolerance',clim)}</div>
{photos(crop)}
{("<img class='hv' src='file://"+imgs[crop]["file"]+"'>") if crop in imgs else ""}
{vb}
<div class='notes'><b>Growing notes (from the Plantings tab):</b> {e(' '.join(stem)) if stem else 'None recorded.'}</div>
<h3 class='th'>All plantings of this variety in the plan (enabled and recommended-but-disabled)</h3>
<table class='pl'><thead><tr><th>Status</th><th>Step</th><th>Action date</th><th>In bag</th><th>Emerges</th><th>First harvest</th><th>Window ends</th><th>Bags</th><th>Qty</th><th>Winter +days</th><th>Est. lb</th><th>Notes</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<div class='ft'>Source: Plantings and Varieties tabs, built {today}. Dates include the winter slowdown (cold germination + short-day growth delay). Generalized zone 8b estimates, not packet data.</div>
</div></section>""")
    index.append({"crop":crop,"page":pg,"bags":float(bagrows.bags_to_plant.sum()),"val":vtot,"ph":bool(vph and vtot[2]>0),"pgal":vgal})
# divider / index page
li="".join(f"<tr><td>{e(x['crop'])}</td><td class='num'>{n(x['bags'])}</td><td class='num'>{_d0(x['val'][0])}</td><td class='num'>{_d0(x['val'][1])}</td><td class='num{" phc" if x["ph"] else ""}'>{("~" if x["ph"] else "")+_d0(x['val'][2])}</td><td class='num{" phc" if x["ph"] else ""}'>{("~$%.2f"%x["pgal"] if x["ph"] else "$%.2f"%x["pgal"]) if x["pgal"] else "&ndash;"}</td><td class='num'>{x['page']}</td></tr>" for x in index)
cover=f"""<section class='page'><div class='inner'><div class='hd'><div><div class='kick'>Appendix A</div><h1>Variety summaries</h1></div><div class='pn'>Report page {FIRST-1}</div></div>
<p class='sum'>One page for each variety with at least one planting enabled (bags_to_plant above 0). Each page gives the planting conditions and data held in the Plan tab, then every planting of that variety in the plan: enabled ones, and ones the plan recommends that are currently disabled.</p>
<table class='pl idx'><thead><tr><th>Variety</th><th>Bags enabled</th><th>Wholesale $</th><th>Retail $</th><th>Farmers mkt $</th><th>Farmers mkt $ per gal soil</th><th>Report page</th></tr></thead><tbody>{li}</tbody></table><p class='fn'><span class='phc'>~ orange italic</span> = relies on a PLACEHOLDER farmers-market price extrapolated from wholesale (average farmers-market/wholesale ratio); see Market Prices. Revenue per gallon = projected value of enabled plantings / (bags x preferred bag gallons); &ndash; = no bags enabled or no price.</p></div></section>"""
CSS="""@page{size:Letter;margin:0}*{box-sizing:border-box}body{margin:0;font-family:'Helvetica Neue',Arial,sans-serif;color:#1d2b22;font-size:9.5px}
.page{width:8.5in;height:11in;padding:.45in .5in;page-break-after:always;overflow:hidden;position:relative}.inner{transform-origin:top left}
.hd{display:flex;justify-content:space-between;align-items:flex-end;border-bottom:2px solid #2f6b3f;padding-bottom:5px}
.kick{font-size:9px;letter-spacing:.08em;text-transform:uppercase;color:#6b7a70}h1{margin:2px 0 0;font-size:22px;color:#1d4d2b}.pn{font-size:9px;color:#6b7a70}
.sum{margin:8px 0;font-size:10.5px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}.box{border:1px solid #cfd8d1;border-radius:4px;padding:5px 7px}
h3{margin:0 0 3px;font-size:10px;color:#2f6b3f;text-transform:uppercase;letter-spacing:.05em}.kv{width:100%;border-collapse:collapse}.kv th{text-align:left;font-weight:600;width:48%;padding:1.5px 4px 1.5px 0;color:#44544a;vertical-align:top}.kv td{padding:1.5px 0}
.notes{margin:8px 0;padding:6px 8px;background:#f1f6f2;border-left:3px solid #2f6b3f;line-height:1.35}.th{margin:10px 0 4px}
table.pl{width:100%;border-collapse:collapse;font-size:8.3px}.pl th{background:#2f6b3f;color:#fff;text-align:left;padding:3px 4px;font-weight:600}.pl td{padding:2.5px 4px;border-bottom:1px solid #e1e7e2;vertical-align:top}
.pl tr.on td{background:#fffbe0}.pl tr.on td.st{font-weight:700;color:#1d4d2b}.pl td{white-space:nowrap}.pl td.nt{white-space:normal}.pl tr.off td{color:#7a847d}.pl td.st{font-size:7.5px;letter-spacing:.03em}.pl .num{text-align:right}.pl td.nt{font-weight:400;color:#55645a;max-width:170px}
.ph{display:flex;gap:6px;margin:8px 0 0}.ph figure{margin:0;flex:1}.ph img{width:100%;height:120px;object-fit:cover;border-radius:3px}.ph figcaption{font-size:8px;color:#44544a;text-align:center}.cr{font-size:6.5px;color:#7a847d;margin-top:2px}.val{margin-top:5px}.val table{table-layout:fixed;width:100%}.val th:nth-child(1){width:12%}.val th:nth-child(2){width:9%}.val th:nth-child(3){width:12%}.val th:nth-child(4){width:17%}.val th:nth-child(5){width:50%}.val td:first-child{white-space:normal}.phc,.phr td{color:#c55a11;font-style:italic}.fn{font-size:8px;color:#6b7a70}.val .src{font-size:6px;color:#6b7a70}.hv{display:block;width:100%;margin:8px 0 0}.ft{margin-top:8px;font-size:8px;color:#6b7a70}table.idx{width:85%;font-size:10px}"""
JS="""document.querySelectorAll('.page').forEach(p=>{const i=p.querySelector('.inner');const avail=p.clientHeight-0.9*96;const h=i.scrollHeight;if(h>avail){const s=avail/h;i.style.transform='scale('+s+')';i.style.width=(100/s)+'%';}});"""
doc=f"<!doctype html><meta charset='utf-8'><style>{CSS}</style><body>{cover}{''.join(pages)}<script>{JS}</script>"
tmp=OUT+".html"; open(tmp,"w").write(doc)
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(); pg=b.new_page(); pg.goto("file://"+tmp); pg.wait_for_timeout(300)
    sc=pg.evaluate("[...document.querySelectorAll('.inner')].map(i=>i.style.transform||'')")
    pg.pdf(path=OUT,width="8.5in",height="11in",print_background=True,margin={"top":"0","bottom":"0","left":"0","right":"0"}); b.close()
os.remove(tmp)
if IDX: json.dump(index,open(IDX,"w"))
print("appendix pages:",len(crops)+1,"scaled:",sum(1 for s in sc if s))
