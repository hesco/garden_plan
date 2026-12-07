#!/usr/bin/env python3
"""Seed ingest: turn seed-vendor product pages into a new Varieties row, a Seed vendors row and dated Seed costs rows.

  seed_ingest.py fetch URL [URL ...] [--out DIR] [--sleep 5]      download + parse pages  -> DIR/<slug>.json (one record per URL;
        default DIR: data/local/seed_ingest/ in this repository, your local data; seed_ingest_example/ holds the parser's samples)
  seed_ingest.py fetch --html saved_page.html --url URL           parse a page you saved from your browser (offline)
  fetch --render URL                                              load the page in headless Chromium first (JavaScript-built pages; needs playwright)
  seed_ingest.py apply WORKBOOK.ods REC.json [REC.json ...] [--name "Arugula 'Wild Rocket'"] [--base "Arugula (variety TBD)"] [--update]
        edits WORKBOOK.ods IN PLACE (previous version kept as WORKBOOK.before-ingest.ods); close the file in LibreOffice first.
        (old form still works: apply IN.ods OUT.ods REC.json ... writes a new file and leaves IN alone)
  seed_ingest.py fill WORKBOOK.ods [--variety NAME] [--crop CROP] [--all-rows]   fill BLANK Varieties cells (rows made by this tool) from a generic profile: the
        matching '(variety TBD)' row, else crop_reference.json (28 more crops). Never overwrites a value; filled cells are orange italic = inherited, unverified.
  seed_ingest.py rename WORKBOOK.ods "old name" "new name"                       rename a variety everywhere it is referenced (fixes a badly guessed name)
  seed_ingest.py add URL [URL ...] --workbook WORKBOOK.ods [same options + --render --sleep]    = fetch + apply in one step, nothing to edit by hand
Editing the JSON is optional: only needed to correct something the page parser got wrong (check the 'found / NOT found' lines printed by fetch).

fetch needs only python3 (standard library; --render also needs playwright). It identifies itself honestly, keeps one cookie session, obeys robots.txt,
retries with backoff when a site says 429/503 and waits --sleep seconds between URLs. It does NOT disguise itself or defeat bot protection: sites
that refuse automated requests (Amazon and other big retailers) answer 403/503 - save the page from your browser and use --html instead. It tries, in order: the shop's product JSON (Shopify sites: URL + '.js'), the page's
schema.org JSON-LD, then labelled text on the page ('Days to maturity: 40', 'Planting depth', ...). Every record lists what it found and
what it could not find - review/edit the JSON before applying.  apply needs LibreOffice (soffice) + python3-uno; it starts its own
private headless LibreOffice, so close nothing and do not point it at a file open in a window.

apply, for the records given (one or several URLs for the SAME variety):
  * Seed vendors: one row per vendor (matched by web domain); Seed costs: one dated row per packet option per record
    (re-running the same record on the same date adds nothing); Seed costs.vendor is validated against Seed vendors, .variety against Varieties.
  * Varieties: a new row (unless it exists; --update refreshes it).  Each column = value found on the page(s) (median if several sources
    give numbers) > value from the base row (the generic row of the same crop, e.g. 'Arugula (variety TBD)') > blank.  plants_per_bag and
    est_yield_lb_per_plant are re-derived when the page gives a different thin-to spacing.  Every input cell is recorded on the Local data
    tab with its source (the URL, 'derived: ...' or 'inherited from ...'), so it survives rebuilds.  New rows start with no Plantings."""
import sys,os,re,json,time,html,statistics,datetime,urllib.request,urllib.parse
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
VERSION="2026-12-06d"
UA="Mozilla/5.0 (compatible; garden-plan seed-ingest; personal use)"
FR={"⅛":.125,"¼":.25,"⅜":.375,"½":.5,"¾":.75,"⅓":.333,"⅔":.667}
# ================================================================ parsing (stdlib only)
import http.cookiejar,urllib.robotparser,urllib.error,random
_JAR=http.cookiejar.CookieJar(); _OPEN=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_JAR))   # one session: cookies persist across requests
_ROBOTS={}
HEADERS={"User-Agent":UA,"Accept":"text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.5","Accept-Language":"en-US,en;q=0.8","Accept-Encoding":"identity","Connection":"keep-alive"}
def allowed(url):
    """honour robots.txt (a missing / unreadable robots.txt means allowed)"""
    u=urllib.parse.urlparse(url); host=f"{u.scheme}://{u.netloc}"
    if host not in _ROBOTS:
        rp=urllib.robotparser.RobotFileParser(); 
        try: rp.parse(_OPEN.open(urllib.request.Request(host+"/robots.txt",headers=HEADERS),timeout=15).read().decode("utf-8","replace").splitlines())
        except Exception: rp=None
        _ROBOTS[host]=rp
    rp=_ROBOTS[host]; return True if rp is None else rp.can_fetch(UA,url)
def get(url,timeout=30,tries=4):
    """polite GET: shared cookie session, retries with backoff (honours Retry-After) on 429/5xx"""
    last=None
    for k in range(tries):
        try:
            with _OPEN.open(urllib.request.Request(url,headers=HEADERS),timeout=timeout) as r: return r.read().decode(r.headers.get_content_charset() or "utf-8","replace")
        except urllib.error.HTTPError as e:
            last=e
            if e.code not in(429,500,502,503,504) or k==tries-1: break
            ra=e.headers.get("Retry-After",""); wait=min(float(ra),120) if ra.replace(".","",1).isdigit() else (5*2**k)+random.uniform(0,2)
            print(f"   HTTP {e.code} from {urllib.parse.urlparse(url).netloc}; waiting {wait:.0f}s (try {k+1}/{tries-1})"); time.sleep(wait)
        except (urllib.error.URLError,TimeoutError) as e:
            last=e
            if k==tries-1: break
            time.sleep(3*2**k)
    raise last
def render(url,timeout=45):
    """optional: let a real (headless Chromium) browser load the page so JavaScript-built content appears. Needs playwright + chromium."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b=pw.chromium.launch(); ctx=b.new_context(locale="en-US"); pg=ctx.new_page()
        pg.goto(url,timeout=timeout*1000,wait_until="domcontentloaded")
        try: pg.wait_for_load_state("networkidle",timeout=15000)
        except Exception: pass
        h=pg.content(); b.close(); return h
def inches(t):
    """first length in text -> inches (None if none)"""
    t=t or ""
    m=re.search(r"(\d+)\s+(\d+)\s*/\s*(\d+)|(\d+)\s*/\s*(\d+)|(\d+(?:\.\d+)?)\s*([⅛¼⅜½¾⅓⅔])?|([⅛¼⅜½¾⅓⅔])",t)
    if not m: return None
    if m.group(1): v=int(m.group(1))+int(m.group(2))/int(m.group(3))
    elif m.group(4): v=int(m.group(4))/int(m.group(5))
    elif m.group(6): v=float(m.group(6))+(FR[m.group(7)] if m.group(7) else 0)
    else: v=FR[m.group(8)]
    tail=t[m.end():m.end()+12].lower()
    if tail.lstrip().startswith(("cm","centim")): v/=2.54
    elif tail.lstrip().startswith(("mm","millim")): v/=25.4
    return round(v,3)
def inches_mid(t):
    """'1/4-1/2 inch' -> midpoint 0.375; single value as inches()"""
    t=t or ""; a=inches(t)
    if a is None: return None
    m=re.search(r"(?:-|–|—|\bto\b)\s*(\d+\s+\d+\s*/\s*\d+|\d+\s*/\s*\d+|\d+(?:\.\d+)?[⅛¼⅜½¾]?|[⅛¼⅜½¾])",t)
    if m:
        b=inches(m.group(1)); 
        if b is not None and b>=a: return round((a+b)/2,3)
    return a
def rng(a,b): 
    a=float(a); return (a+float(b))/2 if b else a
class _Text(__import__("html.parser",fromlist=["HTMLParser"]).HTMLParser):
    BLOCK={"p","div","br","li","tr","h1","h2","h3","h4","h5","h6","section","table","ul","ol","dt","dd","td","th"}
    def __init__(s): super().__init__(); s.out=[]; s.skip=0; s.title=""; s.meta={}; s._t=False
    def handle_starttag(s,t,a):
        a=dict(a)
        if t in("script","style","noscript","svg"): s.skip+=1
        if t=="title": s._t=True
        if t=="meta" and (a.get("property") or a.get("name")) and a.get("content"): s.meta[(a.get("property") or a.get("name")).lower()]=a["content"]
        if t in s.BLOCK: s.out.append("\n")
    def handle_endtag(s,t):
        if t in("script","style","noscript","svg"): s.skip=max(0,s.skip-1)
        if t=="title": s._t=False
        if t in s.BLOCK: s.out.append("\n")
    def handle_data(s,d):
        if s._t: s.title+=d
        if not s.skip: s.out.append(d)
def visible_text(h):
    p=_Text(); p.feed(h); t=html.unescape("".join(p.out)); t=re.sub(r"[ \t ]+"," ",t); t=re.sub(r"\n\s*\n+","\n",t)
    return t.strip(),p.title.strip(),p.meta
def jsonld(h):
    out=[]
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>',h,re.S|re.I):
        try: j=json.loads(m.group(1))
        except Exception: continue
        stack=[j]
        while stack:
            x=stack.pop()
            if isinstance(x,list): stack+=x
            elif isinstance(x,dict):
                if x.get("@graph"): stack+=x["@graph"]
                if "Product" in (x.get("@type") if isinstance(x.get("@type"),list) else [x.get("@type")]): out.append(x)
    return out
def clean_money(v):
    try: return round(float(str(v).replace("$","").replace(",","")),2)
    except Exception: return None
def packet_info(label):
    n=w=None; label=label or ""
    m=re.search(r"(\d[\d,]*)\s*(?:seeds?|s\b)",label,re.I)
    if m: n=int(m.group(1).replace(",",""))
    m=re.search(r"((?:\d+\s+)?\d+\s*/\s*\d+|\d+(?:\.\d+)?)\s*(kg|g|gram|grams|oz|ounce|ounces|lb|lbs|pound|pounds)\b",label,re.I)
    if m:
        q=m.group(1); 
        if "/" in q:
            parts=q.replace("/"," / ").split(); i=parts.index("/"); whole=float(parts[0]) if i==2 else 0.0; v=whole+float(parts[i-1])/float(parts[i+1])
        else: v=float(q)
        u=m.group(2).lower(); f={"kg":1000,"g":1,"gram":1,"grams":1,"oz":28.349523,"ounce":28.349523,"ounces":28.349523,"lb":453.59237,"lbs":453.59237,"pound":453.59237,"pounds":453.59237}[u]
        w=round(v*f,3)
    return n,w
def parse(page,url,shop=None):
    text,title,meta=visible_text(page) if page else ("","",{})
    dom=urllib.parse.urlparse(url).netloc.lower().removeprefix("www.")
    ld=jsonld(page) if page else []
    rec={"source_url":url,"retrieved":datetime.date.today().isoformat(),"retrieved_via":"fetch","vendor":{},"product":{},"offers":[],"facts":{},"found":[],"missing":[]}
    name=(shop or {}).get("title") or (ld[0].get("name") if ld else "") or meta.get("og:title") or (re.split(r"\s[|–—-]\s",title)[0] if title else "")
    site=meta.get("og:site_name") or ((re.split(r"\s[|–—]\s",title)[1].strip() if title and re.search(r"\s[|–—]\s",title) else "")) or ""
    brand=""
    if ld:
        b=ld[0].get("brand"); brand=(b.get("name") if isinstance(b,dict) else b) or ""
    rec["vendor"]={"name":(site or brand or (shop or {}).get("vendor") or dom).strip(),"domain":dom,"website":f"https://{dom}"}
    desc=(shop or {}).get("description") or (ld[0].get("description") if ld else "") or meta.get("og:description") or meta.get("description") or ""
    rec["product"]={"name":name.strip(),"description":re.sub(r"<[^>]+>"," ",html.unescape(desc)).strip()[:600]}
    # offers: shop variants > JSON-LD offers
    if shop and shop.get("variants"):
        for v in shop["variants"]:
            p=v.get("price"); p=(p/100 if isinstance(p,int) else clean_money(p))
            lab=v.get("title") if v.get("title") not in(None,"Default Title") else name
            n,w=packet_info(lab+" "+(v.get("public_title") or "")); 
            rec["offers"].append({"sku":v.get("sku") or "","label":lab,"price_usd":p,"seed_count":n,"weight_g":w,"in_stock":v.get("available")})
    elif ld:
        offs=ld[0].get("offers") or []; offs=offs if isinstance(offs,list) else [offs]
        if offs and offs[0].get("@type")=="AggregateOffer": offs=offs[0].get("offers") or offs
        for o in offs:
            n,w=packet_info((o.get("name") or "")+" "+name)
            rec["offers"].append({"sku":o.get("sku") or ld[0].get("sku") or "","label":o.get("name") or name,"price_usd":clean_money(o.get("price")),"seed_count":n,"weight_g":w,
                                  "in_stock":("instock" in str(o.get("availability","")).lower()) if o.get("availability") else None})
    # text fallbacks for the offer
    if not rec["offers"] or all(o["price_usd"] is None for o in rec["offers"]):
        m=re.search(r"\$\s*(\d+(?:\.\d{2})?)",text)
        sk=re.search(r"\bSKU\s*[:#]?\s*([A-Z0-9\-]+)",text,re.I); n,w=packet_info(text[:3000])
        if m: rec["offers"]=[{"sku":sk.group(1) if sk else "","label":name,"price_usd":float(m.group(1)),"seed_count":n,"weight_g":w,"in_stock":None}]
    so=swatch_offers(page,text)
    if len(so)>1 or (so and not rec["offers"]): rec["offers"]=so; rec["found_offers_from"]="size swatches on the page"
    to=text_offers(text) if not so else []
    if len(to)>len(rec["offers"]):                       # the page lists more size options than its structured data does
        pid=re.search(r"(?:Product ID|Item\s*(?:#|no\.?|number)|SKU)\s*[:#]?\s*([A-Za-z0-9][A-Za-z0-9.\-]*)",text,re.I)
        pid=pid.group(1) if pid else (rec["offers"][0]["sku"] if rec["offers"] else "")
        if not pid:
            m=re.search(r"-([0-9A-Za-z]+)\.\d+\.html",url); pid=m.group(1) if m else ""
        pid=re.sub(r"\.\d+$","",pid); codes=variation_codes(page,url)
        for o in to:
            c=codes.get(re.sub(r"\s+"," ",o["label"]).lower(),"")
            o["sku"]=f"{pid}.{c}" if c and pid else pid
        rec["offers"]=to; rec["found_offers_from"]="page text (all size options)"
    for o in rec["offers"]:
        if not o["seed_count"] and not o["weight_g"]:
            m=re.search(r"(\d[\d,]*)\s*seeds",text[:4000],re.I)
            if m and len(rec["offers"])==1: o["seed_count"]=int(m.group(1).replace(",",""))
    # facts from labelled text
    F={}
    def num(key,rx,flags=re.I,**kw):
        m=re.search(rx,text,flags)
        if m: F[key]={"text":m.group(0).strip()[:80],"num":rng(m.group(1),m.group(2) if m.lastindex and m.lastindex>=2 else None)}
    num("days_to_maturity",r"days?\s+to\s+(?:maturity|harvest)\s*[:\-]?\s*(\d+)(?:\s*(?:-|–|to)\s*(\d+))?")
    if "days_to_maturity" not in F: num("days_to_maturity",r"(\d+)(?:\s*(?:-|–|to)\s*(\d+))?\s*days?\s+to\s+(?:maturity|harvest)")
    if "days_to_maturity" not in F: num("days_to_maturity",r"(\d+)(?:\s*(?:-|–|to)\s*(\d+))?\s*days?\s+(?:from|after)\s+(?:\w+\s+)?(?:direct[- ]?)?(?:seed|sow|plant)\w*")
    num("days_to_germination",r"days?\s+to\s+germinat\w*\s*[:\-]?\s*(\d+)(?:\s*(?:-|–|to)\s*(\d+))?")
    if "days_to_germination" not in F:
        m=re.search(r"(?:emerge|emergence|germinat\w*)[^\n.]{0,40}?(\d+)\s*(?:-|–|to)\s*(\d+)\s*weeks?",text,re.I)
        if m: F["days_to_germination"]={"text":m.group(0).strip()[:80],"num":rng(m.group(1),m.group(2))*7}
    m=re.search(r"(?:planting|sowing|seed)\s+depth\s*[:\-]?\s*([^\n.;]{1,40})",text,re.I) or re.search(r"(?:sow|plant)\w*\s+(?:seeds?\s+)?([^\n.;]{0,12}?(?:\d|[⅛¼⅜½¾])[^\n.;]{0,10}?(?:inch|in\b|\"|cm|mm))[^\n.;]{0,20}deep",text,re.I)
    if m and inches(m.group(1)) is not None: F["planting_depth_in"]={"text":m.group(0).strip()[:80],"num":inches_mid(m.group(1))}
    m=re.search(r"thin(?:ned)?\s+(?:plants?\s+|seedlings?\s+)?to\s+(?:about\s+)?([^\n.;,]{1,28}?(?:inch|in\b|\"|cm))",text,re.I)
    if m and inches(m.group(1)) is not None: F["thin_to_in"]={"text":m.group(0).strip()[:80],"num":inches_mid(m.group(1))}
    m=re.search(r"(?:plant\s+)?spac(?:e|ed|ing)\s*[:\-]?\s*(?:plants?\s+)?([^\n.;,]{1,16}?(?:inch|in\b|\"|cm))\s*apart",text,re.I)
    if m and inches(m.group(1)) is not None and "thin_to_in" not in F: F["spacing_in"]={"text":m.group(0).strip()[:80],"num":inches(m.group(1))}
    m=re.search(r"rows?\s+(\d+)(?:\s*(?:-|–|to)\s*(\d+))?\s*(?:inches|in\b|\")\s*apart",text,re.I)
    if m: F["row_spacing_in"]={"text":m.group(0).strip()[:80],"num":rng(m.group(1),m.group(2))}
    m=re.search(r"life\s*cycle\s*[:\-]?\s*(annual|perennial|biennial)",text,re.I)
    if m: F["annual_perennial"]={"text":m.group(0).strip()[:60],"value":m.group(1).lower()}
    m=re.search(r"\b(full sun(?:\s*(?:to|/|-)\s*(?:partial|part)\s+shade)?|partial shade|part shade|full shade)",text,re.I)
    if m: F["sun"]={"text":m.group(1)}
    m=re.search(r"frost[\s-]*(?:hardy|tolerant)\s*[:\-]?\s*(yes|no)?",text,re.I)
    if m: F["frost_hardy"]={"text":m.group(0).strip(),"value":(m.group(1) or "yes").lower()}
    m=re.search(r"(?:sowing|planting)\s+(?:season|time|dates?)\s*[:\-]?\s*([^\n]{1,120})",text,re.I)
    if m: F["sowing_season"]={"text":m.group(1).strip()}
    m=re.search(r"(?:latin|botanical|scientific)\s+name\s*[:\-]?\s*([A-Z][a-z]+\s+[a-z\-]+(?:\s+(?:var|subsp)\.\s+[a-z\-]+)?)",text,re.I)
    if m: F["latin_name"]={"text":m.group(1).strip()}
    m=re.search(r"(?:plant\s+)?height\s*[:\-]?\s*(\d+(?:\s*(?:-|–|to)\s*\d+)?\s*(?:inches|in\b|\"|cm|ft|feet))",text,re.I)
    if m: F["height"]={"text":m.group(1)}
    qf=quick_facts(page)
    if qf.get("days to maturity"):
        m=re.search(r"(\d+)(?:\s*(?:-|–|to)\s*(\d+))?",qf["days to maturity"])
        if m: F["days_to_maturity"]={"text":"Days To Maturity: "+qf["days to maturity"],"num":rng(m.group(1),m.group(2))}
    if qf.get("life cycle"):
        m=re.search(r"annual|perennial|biennial",qf["life cycle"],re.I)
        if m: F["annual_perennial"]={"text":"Life Cycle: "+qf["life cycle"],"value":m.group(0).lower()}
    if qf.get("latin name"): F["latin_name"]={"text":qf["latin name"]}
    if qf.get("hybrid status"): F["hybrid_status"]={"text":qf["hybrid status"]}
    m=re.search(r"seeds?\s+([\d./⅛¼½¾]{1,6})\s*(?:\"|in\b|inch(?:es)?)\s*apart",text,re.I)
    if m and "spacing_in" not in F and "thin_to_in" not in F and inches(m.group(1)) is not None: F["spacing_in"]={"text":m.group(0)[:80],"num":inches(m.group(1))}
    sp=find_seeds_per_lb(text)
    if sp: F["seeds_per_lb"]=sp
    rec["facts"]=F; apply_seed_estimates(rec)
    want=["days_to_maturity","days_to_germination","planting_depth_in","thin_to_in","spacing_in","row_spacing_in","annual_perennial","sun","frost_hardy","sowing_season","latin_name","height","seeds_per_lb"]
    rec["found"]=[k for k in want if k in F]; rec["missing"]=[k for k in want if k not in F]+(["price"] if not rec["offers"] or rec["offers"][0]["price_usd"] is None else [])
    # crop / cultivar guess:  'Arugula Seeds, Wild Rocket'  ->  crop Arugula, cultivar Wild Rocket
    rec["product"]["name"]=re.sub(r"^\s*amazon\.com\s*:\s*","",rec["product"]["name"],flags=re.I)
    nm=re.sub(r"\s*[|–—]\s*.*$","",rec["product"]["name"]); nm=re.sub(r"\b(organic|heirloom|seeds?|seed packet)\b","",nm,flags=re.I)
    parts=[p.strip(" ,-") for p in re.split(r",|\s[-–—]\s",nm) if p.strip(" ,-")]
    rec["product"]["crop_guess"]=parts[0] if parts else ""; rec["product"]["cultivar_guess"]=", ".join(parts[1:])
    segs=[x for x in urllib.parse.urlparse(url).path.strip("/").split("/")[:-1] if x and x not in("products","product","shop","vegetables","herbs","flowers","fruits","collections","seeds","dp","gp","itm","ip","p","listing")]
    if segs and len(segs)>=1 and not parts[1:] and parts:
        cat=re.sub(r"s$","",segs[0].replace("-"," ")).strip()
        if cat and cat.lower() not in rec["product"]["crop_guess"].lower():          # name is only the cultivar ('Napoli'): crop from the URL category ('carrots')
            rec["product"]["cultivar_guess"]=rec["product"]["crop_guess"]; rec["product"]["crop_guess"]=cat.title()
    return rec
def swatch_offers(page,text):
    """Demandware/Salesforce size swatches: <li data-attr-value=..> ... <span class="font-weight-bold">1/4 Ounce</span> ... <span class="value" content="22.60">"""
    out=[]; pk=re.search(r"packet\s*:\s*([\d,]+)\s*seeds",text,re.I)
    for m in re.finditer(r'<li[^>]*data-attr-value="([^"]*)"[^>]*>(.*?)</li>',page or "",re.S|re.I):
        b=m.group(2); lab=re.search(r'font-weight-bold">\s*(.*?)\s*</span>',b,re.S); pr=re.search(r'class="value"[^>]*content="([\d.,]+)"',b); sk=re.search(r'data-product="([^"]+)"',b)
        if not lab or not pr: continue
        label=re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>","",lab.group(1)))).strip(); n,w=packet_info(label)
        if label.lower().startswith("packet") and not n and pk: n=int(pk.group(1).replace(",","")); label=f"{label} ({n} seeds)"
        stock=False if re.search(r"out-of-stock|out of stock|sold out|backorder|unavailable",b,re.I) else (True if re.search(r"in-stock|in stock",b,re.I) else None)
        out.append({"sku":sk.group(1) if sk else m.group(1),"label":label,"price_usd":clean_money(pr.group(1)),"seed_count":n,"weight_g":w,"in_stock":stock})
    return out
_G={"lb":453.59237,"lbs":453.59237,"pound":453.59237,"pounds":453.59237,"oz":28.349523,"ounce":28.349523,"ounces":28.349523,"g":1.0,"gram":1.0,"grams":1.0,"kg":1000.0}
def find_seeds_per_lb(text):
    """'Avg. 181,650 seeds/lb' (or per oz / g) -> {"text","num": seeds per pound}"""
    m=re.search(r"([\d,]{3,})\s*seeds?\s*(?:/|per)\s*(lb|lbs|pound|oz|ounce|g|gram|kg)\b",text or "",re.I)
    if not m: return None
    n=float(m.group(1).replace(",","")); return {"text":m.group(0).strip(),"num":round(n/_G[m.group(2).lower()]*453.59237)}
def apply_seed_estimates(rec):
    """weight-only offers get an ESTIMATED seed_count = weight x average seeds per pound (flagged seed_count_estimated)"""
    f=rec["facts"].get("seeds_per_lb")
    if not f: return
    spg=f["num"]/453.59237
    for o in rec["offers"]:
        if not o.get("seed_count") and o.get("weight_g"): o["seed_count"]=int(round(o["weight_g"]*spg)); o["seed_count_estimated"]=True
def quick_facts(page):
    """<h3 title="Days To Maturity">...</h3> ... <h4>38 days</h4> blocks"""
    out={}
    for m in re.finditer(r'<h3 title="([^"]+)">((?:(?!<h3 title=).){0,3500}?)<h4>(.*?)</h4>',page or "",re.S):
        v=re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>","",m.group(3)))).strip()
        if v: out.setdefault(m.group(1).strip().lower(),v)
    return out
_SIZE=re.compile(r"(Packet(?:\s*\([^)]*\))?|\d[\d,]*(?:\.\d+)?\s*(?:seeds?|grams?|g|oz|ounces?|lbs?|pounds?|kg)\b(?:\s*\([^)]*\))?)",re.I)
_PRICE=re.compile(r"\$\s*(\d[\d,]*(?:\.\d{1,2})?)")
def text_offers(text):
    """every 'size ... $price' pair in the product's own text (stops at 'you may also like' style sections)"""
    cut=re.search(r"you may also like|recommended|related products|customers also|recently viewed|similar items",text,re.I)
    lines=[l.strip() for l in (text[:cut.start()] if cut and cut.start()>200 else text).split("\n") if l.strip()]
    out=[]; seen=set()
    for i,l in enumerate(lines):
        m=_SIZE.search(l)
        if not m or re.sub(r"^(size|sizes|option|options)\s*[:\-]?\s*","",l[:m.start()],flags=re.I).strip(" -–•*:|")!="": continue
        pm=_PRICE.search(l[m.end():])
        if not pm and i+1<len(lines) and not _SIZE.match(lines[i+1]): pm=_PRICE.search(lines[i+1])
        if not pm: continue
        label=m.group(1).strip(); price=clean_money(pm.group(1)); k=(label.lower(),price)
        if k in seen or price is None: continue
        seen.add(k); win=" ".join(lines[i:i+3]).lower(); n,w=packet_info(label)
        stock=False if re.search(r"out of stock|sold out|backorder|unavailable",win) else (True if "in stock" in win else None)
        out.append({"sku":"","label":label,"price_usd":price,"seed_count":n,"weight_g":w,"in_stock":stock})
    return out
_ORIG={}
def variation_codes(page,url):
    """Demandware/Salesforce shops link each size to the same product URL with a different .NN. code: anchor text -> code"""
    stem=re.sub(r"\.\d+\.html.*$","",re.sub(r"[?#].*$","",url)); base=os.path.basename(stem); out={}
    for m in re.finditer(r'<a[^>]+href="([^"]*?'+re.escape(base)+r'\.(\d+)\.html[^"]*)"[^>]*>(.*?)</a>',page or "",re.S|re.I):
        t=re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",m.group(3)))).strip()
        if t: out[t.lower()]=m.group(2); _ORIG[t.lower()]=t
    return out
def follow_variants(rec,page,url,pause):
    """sites that show one size's price at a time (Demandware/Salesforce): each size is its own URL (.NN.html) - read each one"""
    codes={t:c for t,c in variation_codes(page,url).items() if _SIZE.search(t)}
    if len(codes)<2 or len(rec["offers"])>=len(codes): return rec
    pid=re.search(r"-([0-9A-Za-z]+)\.\d+\.html",url); pid=pid.group(1) if pid else ""
    offers=[]
    for label,code in codes.items():
        vurl=re.sub(r"\.\d+\.html",f".{code}.html",re.sub(r"[?#].*$","",url))
        try: time.sleep(pause); vp=get(vurl)
        except Exception as e: print(f"   could not read size page {vurl}: {e}"); continue
        vr=parse(vp,vurl); cand=[o for o in vr["offers"] if o["price_usd"] is not None and re.sub(r"\s+"," ",o["label"]).lower()==label] or [o for o in vr["offers"] if o["price_usd"] is not None][:1]
        if not cand: continue
        o=dict(cand[0]); n,w=packet_info(label); o.update({"label":re.sub(r"\s+"," ",_ORIG.get(label,label)).strip(),"sku":f"{pid}.{code}" if pid else code,"seed_count":n or o.get("seed_count"),"weight_g":w or o.get("weight_g")})
        offers.append(o)
    if len(offers)>len(rec["offers"]): rec["offers"]=offers; rec["found_offers_from"]="one page per size option"
    return rec
def follow_weight_endpoint(rec,page,url,pause):
    """the 'Avg. N seeds/lb' line often appears only after a bulk size is selected: ask the shop's size endpoint for one weight-only size"""
    if "seeds_per_lb" in rec["facts"] or not any(o.get("weight_g") and not o.get("seed_count") for o in rec["offers"]): return rec
    for o in rec["offers"]:
        if not (o.get("weight_g") and not o.get("seed_count")) or not o.get("sku"): continue
        m=re.search(r'data-product="'+re.escape(o["sku"])+r'"[^>]*?href="([^"]+)"',page or "")
        if not m: continue
        try: time.sleep(pause); body=get(html.unescape(m.group(1)))
        except Exception as e: print("   could not read size data:",e); return rec
        txt=html.unescape(re.sub(r"<[^>]+>"," ",body.replace("\\u003c","<").replace("\\n"," ")))
        sp=find_seeds_per_lb(txt)
        if sp: rec["facts"]["seeds_per_lb"]=sp; rec["found"].append("seeds_per_lb"); apply_seed_estimates(rec)
        return rec
    return rec
def slug(s): return re.sub(r"[^a-z0-9]+","-",s.lower()).strip("-")[:60] or "record"
def cmd_fetch(args): return fetch_records(args)
# Your fetched records and pages are local data: DATA/local/seed_ingest/ (gitignored), DATA as data_root() finds it. Before 2026-12 the default was
# ./seed_ingest relative to where you ran the script (repo root or scripts/); those files are moved on the next fetch.
# seed_ingest_example/ (tracked) holds the samples the parser is checked against: one or more per supported vendor.
def data_root():
    """The garden's data folder, the way `garden` finds it: $GARDEN_HOME, else the nearest garden.toml at or above the
    current folder (its [paths] data, default data/), else this repository's data/."""
    if os.environ.get("GARDEN_HOME"): return os.path.abspath(os.environ["GARDEN_HOME"])
    d=os.getcwd()
    while True:
        t=os.path.join(d,"garden.toml")
        if os.path.isfile(t):
            rel="data"
            try:
                try: import tomllib
                except ImportError: import tomli as tomllib
                rel=tomllib.load(open(t,"rb")).get("paths",{}).get("data") or "data"
            except Exception: pass
            return os.path.normpath(os.path.join(d,os.path.expanduser(rel)))
        if os.path.dirname(d)==d: break
        d=os.path.dirname(d)
    return os.path.normpath(os.path.join(HERE,"..","data"))
DEFAULT_OUT=os.path.join(data_root(),"local","seed_ingest")
def migrate_legacy_out(dest=DEFAULT_OUT):
    olds=[]
    for c in (os.path.join(HERE,"..","seed_ingest"),os.path.join(HERE,"seed_ingest"),os.path.join(os.getcwd(),"seed_ingest")):
        c=os.path.normpath(c)
        if c!=dest and os.path.isdir(c) and c not in olds: olds.append(c)
    for old in olds:
        files=[f for f in os.listdir(old) if os.path.isfile(os.path.join(old,f))]
        if not files: continue
        os.makedirs(dest,exist_ok=True); moved=kept=0
        for f in files:
            if os.path.exists(os.path.join(dest,f)): kept+=1; continue
            os.replace(os.path.join(old,f),os.path.join(dest,f)); moved+=1
        print(f"moved {moved} file(s) from {old} to {dest}"+(f"; {kept} left there because {dest} already has a file of that name" if kept else ""))
        try: os.rmdir(old)
        except OSError: pass
def fetch_records(args):
    out=None; sl=5.0; html_file=None; url=None; urls=[]; rend=False
    i=0
    while i<len(args):
        a=args[i]
        if a=="--out": out=args[i+1]; i+=2
        elif a=="--sleep": sl=float(args[i+1]); i+=2
        elif a=="--html": html_file=args[i+1]; i+=2
        elif a=="--url": url=args[i+1]; i+=2
        elif a=="--render": rend=True; i+=1
        else: urls.append(a); i+=1
    if out is None: migrate_legacy_out(); out=DEFAULT_OUT
    os.makedirs(out,exist_ok=True); print(f"seed_ingest {VERSION}")
    jobs=[]; paths=[]
    if html_file: jobs.append((url or "https://unknown.invalid/"+slug(os.path.basename(html_file)),open(html_file,encoding="utf-8",errors="replace").read(),None))
    for k,u in enumerate(urls):
        if k: time.sleep(sl)
        shop=None; pg=""
        if not allowed(u): print(f"skipped {u}: the site's robots.txt asks automated tools not to fetch it. Save the page from your browser and use:  fetch --html saved.html --url {u}"); continue
        try: pg=render(u) if rend else get(u)
        except Exception as e:
            print("could not fetch",u,":",e)
            if isinstance(e,urllib.error.HTTPError) and e.code in(403,429,503): print("   The site is refusing automated requests (common for large retailers). Not worked around: open the page in your browser, save it (Ctrl+S, 'Webpage, HTML only'), then run:  fetch --html saved.html --url "+u)
            continue
        if re.search(r"/products/[^/?#]+",u):
            try: time.sleep(1); shop=json.loads(get(re.sub(r"[?#].*$","",u).rstrip("/")+".js"))
            except Exception: shop=None
        jobs.append((u,pg,shop))
    for u,pg,shop in jobs:
        rec=parse(pg,u,shop)
        if not html_file: rec=follow_variants(rec,pg,u,sl); rec=follow_weight_endpoint(rec,pg,u,sl)
        p=os.path.join(out,slug(urllib.parse.urlparse(u).netloc.removeprefix("www.")+"-"+urllib.parse.urlparse(u).path.strip("/").split("/")[-1])+".json")
        json.dump(rec,open(p,"w"),indent=1,ensure_ascii=False); paths.append(p)
        if pg and not html_file: open(p[:-5]+".html","w",encoding="utf-8").write(pg); print("   raw page saved:",p[:-5]+".html")          # kept beside the record (for checking / re-parsing: fetch --html)
        print(f"{p}\n   vendor: {rec['vendor']['name']} ({rec['vendor']['domain']})  product: {rec['product']['name']}\n   {len(rec['offers'])} price option(s): {[(o['label'],o['price_usd']) for o in rec['offers']]}\n   found: {', '.join(rec['found']) or '-'}\n   NOT found: {', '.join(rec['missing']) or '-'}")
    return paths
# ================================================================ apply (LibreOffice)
def cmd_apply(args):
    update="--update" in args; args=[a for a in args if a!="--update"]; name=base=None; rest=[]; i=0
    while i<len(args):
        if args[i]=="--name": name=args[i+1]; i+=2
        elif args[i]=="--base": base=args[i+1]; i+=2
        else: rest.append(args[i]); i+=1
    if len(rest)<2: sys.exit(__doc__)
    IN=_need_workbook(rest[0]); inplace=not rest[1].lower().endswith(".ods")
    OUT=os.path.join(os.path.dirname(IN),"."+os.path.basename(IN)+".ingest-tmp.ods") if inplace else os.path.abspath(rest[1])
    for _p in (rest[1:] if inplace else rest[2:]):
        if not os.path.isfile(_p): sys.exit(f"record file not found: {os.path.abspath(_p)}")
    recs=[json.load(open(p)) for p in (rest[1:] if inplace else rest[2:])]
    if not recs: sys.exit("no record .json files given")
    if not name and any(m in r["vendor"]["domain"] for r in recs for m in MARKETPLACES):
        sys.exit("Marketplace listings (Amazon etc.) have seller-written titles, so the variety name can't be guessed reliably. Rerun with --name \"Crop 'Cultivar'\" (e.g. --name \"Good King Henry 'Gaea's Blessing'\").")
    lock=os.path.join(os.path.dirname(IN),".~lock."+os.path.basename(IN)+"#")
    if inplace and os.path.exists(lock): sys.exit(f"{IN} looks open in LibreOffice (found {lock}). Close it first, then rerun.")
    import shutil,socket,subprocess,tempfile
    if not shutil.which("soffice"): sys.exit("soffice not found: install libreoffice-calc")
    try: import uno  # noqa
    except ImportError: sys.exit("python3 cannot import 'uno': install python3-uno")
    s=socket.socket(); s.bind(("localhost",0)); PORT=s.getsockname()[1]; s.close(); os.environ["GARDEN_UNO_PORT"]=str(PORT)
    prof=tempfile.mkdtemp(prefix="garden_lo_profile_")
    lo=subprocess.Popen(["soffice","-env:UserInstallation=file://"+prof,"--headless","--invisible","--norestore","--nologo",f"--accept=socket,host=localhost,port={PORT};urp;"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    had_lock=os.path.exists(lock)
    try:
        for _ in range(60):
            try: socket.create_connection(("localhost",PORT),1).close(); break
            except OSError: time.sleep(1)
        else: sys.exit("LibreOffice did not start")
        time.sleep(2); _apply(IN,OUT,recs,name,base,update)
        if inplace:
            bak=IN[:-4]+".before-ingest.ods"; shutil.copy2(IN,bak); os.replace(OUT,IN); print(f"updated {IN} in place (previous version kept as {bak})")
    finally:
        if inplace and os.path.exists(OUT): os.remove(OUT)
        for _f in (lock,os.path.join(os.path.dirname(IN),".~lock."+os.path.basename(OUT)+"#")):
            if not had_lock and os.path.exists(_f): os.remove(_f)
        lo.terminate()
        try: lo.wait(10)
        except Exception: lo.kill()
        shutil.rmtree(prof,ignore_errors=True)
MARKETPLACES=("amazon.","ebay.","etsy.","walmart.","temu.","aliexpress.")
def load_reference():
    # data/crops/crop_reference.json (shared data, since 2026-12); a copy beside this script still works
    cands=[os.path.join(data_root(),"crops","crop_reference.json"),os.path.join(HERE,"..","data","crops","crop_reference.json"),os.path.join(HERE,"crop_reference.json")]
    try: return json.load(open(next((c for c in cands if os.path.exists(c)),cands[0])))
    except Exception: return {"aliases_to_rows":{},"crops":{}}
def _norm(t): return re.sub(r"\s+"," ",re.sub(r"[^a-z0-9' ]"," ",re.sub(r"\(.*?\)","",(t or "").lower()))).strip()
def _sing(w): return w[:-1] if len(w)>3 and w.endswith("s") and not w.endswith("ss") else w
def cand_texts(key,crop_guess,urls,extra=None):
    out=[x for x in (extra,crop_guess,re.sub(r"'.*?'","",key or ""),key) if x]
    for u in urls:
        segs=[x for x in urllib.parse.urlparse(u).path.strip("/").split("/")[:-1] if x and x not in("products","product","shop","vegetables","herbs","flowers","fruits","collections","seeds","dp","gp","itm","ip","p","listing")]
        out+= [x.replace("-"," ") for x in segs]
    return out
def resolve_profile(cands,keys,exclude=None):
    """-> ('row',workbook key) | ('ref',name,values) | None.  order per candidate text: alias->workbook generic row, workbook row with same first word, reference crop"""
    ref=load_reference(); al=ref.get("aliases_to_rows",{}); crops=ref.get("crops",{}); rk={}
    for n,c in crops.items():
        rk[n]=n
        for a in c.get("aliases",[]): rk[a.lower()]=n
    for t in cands:
        n=_norm(t); words=n.split(); variants=[n,_sing(n)]+[" ".join(words[i:i+2]) for i in range(len(words)-1)]+words+[_sing(w) for w in words]
        for vv in variants:
            if not vv: continue
            if vv in al and al[vv] in keys and al[vv]!=exclude: return ("row",al[vv])
            hit=[k for k in keys if k!=exclude and _sing(_norm(k).split()[0] if _norm(k) else "")==_sing(vv) and "variety tbd" in k.lower()] or [k for k in keys if k!=exclude and _sing(_norm(k).split()[0] if _norm(k) else "")==_sing(vv)]
            if hit and len(vv)>2: return ("row",hit[0])
            if vv in rk: return ("ref",rk[vv],crops[rk[vv]]["values"])
    return None
def _same_option(sc,r,o):
    """is Seed costs row r the same packet option as offer o?  SKU decides when both have one; otherwise label AND seed count / weight"""
    rs=sc.getCellByPosition(3,r-1).String; os_=o["sku"] or ""
    if rs and os_: return rs==os_
    if sc.getCellByPosition(4,r-1).String!=(o["label"] or ""): return False
    rn=sc.getCellByPosition(5,r-1).Value; rw=sc.getCellByPosition(6,r-1).Value
    return (not rn or not o["seed_count"] or rn==o["seed_count"]) and (not rw or not o["weight_g"] or abs(rw-o["weight_g"])<0.01)
def _apply(IN,OUT,recs,name,base,update):
    from gp_common import connect,load_doc,header_map,last_row_with,pv,uno,cn
    d=connect(); doc=load_doc(d,IN); S=doc.Sheets; today=datetime.date.today().isoformat()
    for need in ("Varieties","Local data","Market Prices"):
        if not S.hasByName(need): sys.exit(f"workbook has no '{need}' tab - run build_report.py once (it creates it) and use its output as the input here")
    loc=uno.createUnoStruct("com.sun.star.lang.Locale"); loc.Language="en"; loc.Country="US"; NF=doc.NumberFormats
    def fmt(c):
        k=NF.queryKey(c,loc,False); return k if k!=-1 else NF.addNew(c,loc)
    DATEF,USD,USD4=fmt("YYYY-MM-DD"),fmt('"$"#,##0.00'),fmt('"$"#,##0.0000'); EPOCH=datetime.date(1899,12,30)
    mp=S.getByName("Market Prices")
    def hdr(c,t): 
        c.String=t; mp.copyRange(c.CellAddress,mp.getCellRangeByPosition(0,3,0,3).RangeAddress); c.String=t
    def new_sheet(nm,title,note,heads,widths):
        if S.hasByName(nm): return S.getByName(nm),False
        S.insertNewByName(nm,S.getByName("Market Prices").RangeAddress.Sheet+1+(1 if nm=="Seed costs" else 0)); sh=S.getByName(nm)
        sh.getCellByPosition(0,0).String=title; sh.getCellByPosition(0,0).CharWeight=150; sh.getCellByPosition(0,0).CharHeight=14
        sh.getCellByPosition(0,1).String=note
        for j,h in enumerate(heads): hdr(sh.getCellByPosition(j,3),h); sh.Columns.getByIndex(j).Width=widths[j]
        return sh,True
    sv,_=new_sheet("Seed vendors","Seed vendors: one row per seed company (the vendor name is what Seed costs refers to)",
        "Filled by seed_ingest.py from the pages you give it; edit freely. costs_recorded counts the dated price observations on Seed costs.",
        ["vendor","website","domain","shipping_or_location","notes","first_recorded","costs_recorded"],(7000,6000,4200,5000,9000,3000,3000))
    sc,_=new_sheet("Seed costs","Seed costs: dated observations of seed prices (many per variety, each from exactly one vendor)",
        "One row per packet option per observation date. usd_per_1000_seeds / usd_per_oz are computed. latest_for_vendor marks the newest observation per variety and vendor. Add your own rows by hand too.",
        ["observed_date","variety","vendor","sku","packet_label","seed_count","weight_g","price_usd","usd_per_1000_seeds","usd_per_oz","in_stock","source_url","notes","latest_for_vendor"],
        (3000,7000,6500,2500,6500,2200,2200,2200,3000,2600,2200,11000,8000,3200))
    def nxt(sh):
        r=5
        while sh.getCellByPosition(0,r-1).String!="": r+=1
        return r
    def setc(sh,col,r,v,f=None):
        c=sh.getCellByPosition(col,r-1)
        if v is None or v=="": return
        if isinstance(v,(int,float)) and not isinstance(v,bool): c.Value=v
        else: c.String=str(v)
        if f: c.NumberFormat=f
    # ---- facts merged across records
    def vals(k): return [r["facts"][k]["num"] for r in recs if k in r["facts"] and r["facts"][k].get("num") is not None]
    def texts(k): return [r["facts"][k]["value"] for r in recs if k in r["facts"] and r["facts"][k].get("value")]
    def src(k): return ", ".join(sorted({r["source_url"] for r in recs if k in r["facts"]}))
    v=S.getByName("Varieties"); H=header_map(v,4); last=last_row_with(v,0,5)
    crop=recs[0]["product"].get("crop_guess") or ""; cult=" ".join(filter(None,[recs[0]["product"].get("cultivar_guess")]))
    key=name or (f"{crop} '{cult}'" if cult else crop)
    if not key: sys.exit("could not work out the variety name - pass --name")
    keys={v.getCellByPosition(0,r-1).String:r for r in range(5,last+1)}
    existing=key in keys
    # ---- vendors + costs
    rows_added=0; rows_upd=0; touched=set()
    for rec in recs:
        ven=rec["vendor"]; vl=last_row_with(sv,0,5); vr=None
        for r in range(5,max(vl,5)+1):
            if sv.getCellByPosition(2,r-1).String==ven["domain"]: vr=r; vname=sv.getCellByPosition(0,r-1).String
        if vr is None:
            vr=nxt(sv); vname=ven["name"]
            for j,x in enumerate([ven["name"],ven["website"],ven["domain"],"","",None]): setc(sv,j,vr,x)
            c=sv.getCellByPosition(5,vr-1); c.Value=(datetime.date.fromisoformat(rec["retrieved"])-EPOCH).days; c.NumberFormat=DATEF
            sv.getCellByPosition(6,vr-1).Formula=f"=COUNTIF($'Seed costs'.$C$5:$C$2000;$A{vr})"
        for o in rec["offers"]:
            dser=(datetime.date.fromisoformat(rec["retrieved"])-EPOCH).days; hit=None
            for r in range(5,nxt(sc)):      # same variety + vendor + page + day, same sku or same label = the same observation: update it
                if sc.getCellByPosition(1,r-1).String==key and sc.getCellByPosition(2,r-1).String==vname and sc.getCellByPosition(11,r-1).String==rec["source_url"] and abs(sc.getCellByPosition(0,r-1).Value-dser)<1 \
                   and r not in touched and _same_option(sc,r,o): hit=r; break
            if hit:
                r=hit; touched.add(r)
                for j,x in ((3,o["sku"]),(4,o["label"]),(5,o["seed_count"]),(6,o["weight_g"]),(7,o["price_usd"])):
                    c=sc.getCellByPosition(j,r-1); old=c.String
                    if x in(None,""): continue
                    if isinstance(x,(int,float)): c.Value=x
                    else: c.String=str(x)
                    if c.String!=old: rows_upd+=1
                setc(sc,10,r,"" if o["in_stock"] is None else ("yes" if o["in_stock"] else "no")); continue
            r=nxt(sc); touched.add(r); c=sc.getCellByPosition(0,r-1); c.Value=(datetime.date.fromisoformat(rec["retrieved"])-EPOCH).days; c.NumberFormat=DATEF
            for j,x in ((1,key),(2,vname),(3,o["sku"]),(4,o["label"]),(5,o["seed_count"]),(6,o["weight_g"]),(7,o["price_usd"])): setc(sc,j,r,x)
            sc.getCellByPosition(7,r-1).NumberFormat=USD
            sc.getCellByPosition(8,r-1).Formula=f'=IF(AND(ISNUMBER($F{r});$F{r}>0;ISNUMBER($H{r}));$H{r}/$F{r}*1000;"")'; sc.getCellByPosition(8,r-1).NumberFormat=USD
            sc.getCellByPosition(9,r-1).Formula=f'=IF(AND(ISNUMBER($G{r});$G{r}>0;ISNUMBER($H{r}));$H{r}/$G{r}*28.349523;"")'; sc.getCellByPosition(9,r-1).NumberFormat=USD
            setc(sc,10,r,"" if o["in_stock"] is None else ("yes" if o["in_stock"] else "no")); setc(sc,11,r,rec["source_url"])
            setc(sc,12,r,"price as listed on the page; read by seed_ingest.py"+(" (reconstructed record)" if "reconstructed" in rec.get("retrieved_via","") else "")+
                 ((f"; seed_count ESTIMATED = weight x avg {rec['facts']['seeds_per_lb']['num']:,.0f} seeds/lb from the page") if o.get("seed_count_estimated") and "seeds_per_lb" in rec["facts"] else ""))
            if o.get("seed_count_estimated"):
                ce=sc.getCellByPosition(5,r-1); ce.CharColor=0xC55A11; ce.CharPosture=uno.Enum("com.sun.star.awt.FontSlant","ITALIC")
            sc.getCellByPosition(13,r-1).Formula=f'=IF($B{r}="";"";IF($A{r}=MAXIFS($A$5:$A$2000;$B$5:$B$2000;$B{r};$C$5:$C$2000;$C{r});"latest";""))'
            rows_added+=1
    # validation lists (vendor -> Seed vendors, variety -> Varieties)
    def lst(sh,col,rng_):
        r=sh.getCellRangeByPosition(col,4,col,1999); va=r.Validation; va.Type=uno.Enum("com.sun.star.sheet.ValidationType","LIST"); va.ShowErrorMessage=True
        va.ErrorMessage="Pick an existing entry (add new vendors on Seed vendors, varieties on Varieties)."; va.setFormula1(rng_); r.Validation=va
    lst(sc,2,"$'Seed vendors'.$A$5:$A$400"); lst(sc,1,"$Varieties.$A$5:$A$400")
    report=[f"variety: {key}  ({'exists' if existing else 'new'})",f"seed costs rows added: {rows_added}, existing same-day rows corrected: {rows_upd} cell(s)"]
    # ---- Varieties row
    if existing and not update:
        report.append("Varieties row already exists: left unchanged (use --update to refresh it from these pages)")
    else:
        prof=None; inputs=[(k,i[1]) for k,i in H.items() if k not in("variety","plantings","bags_enabled")]
        def rowvals(nm):
            rr=keys[nm]; out={}
            for k,ci in inputs:
                bc=v.getCellByPosition(ci,rr-1); out[k]=(bc.Value if bc.Type.value=="VALUE" else (bc.String or None))
            return out
        if base is not None:
            if base not in keys: sys.exit(f"base row '{base}' not found in Varieties")
            prof={"kind":"row","name":base,"values":rowvals(base)}
        else:
            rs=resolve_profile(cand_texts(key,crop,[r["source_url"] for r in recs]),keys,exclude=key)
            if rs and rs[0]=="row": prof={"kind":"row","name":rs[1],"values":rowvals(rs[1])}
            elif rs: prof={"kind":"ref","name":rs[1],"values":dict(rs[2])}
        base=prof["name"] if prof else None
        report.append("generic profile for unlisted fields: "+(f"{'workbook row' if prof['kind']=='row' else 'crop_reference.json'}: {base}" if prof else "(none found: unlisted fields left blank; pass --base ROWNAME or add the crop to crop_reference.json)"))
        tr=keys[key] if existing else last+1
        if not existing: v.copyRange(v.getCellByPosition(0,tr-1).CellAddress,v.getCellRangeByPosition(0,last-1,H["bags_enabled"][1],last-1).RangeAddress); v.getCellByPosition(0,tr-1).String=key
        new={}; srcs={}
        for k,ci in inputs:
            if prof:
                new[k]=prof["values"].get(k); srcs[k]=(f"inherited from '{base}' (generic estimate, not on the page)" if prof["kind"]=="row" else f"inherited from generic reference '{base}' (general horticultural estimate for zone 8b, unverified)")
            else: new[k]=None; srcs[k]="no source (blank)"
        def take(col,numbers=None,text=None,fkey=None):
            n=numbers if numbers else None
            if n: new[col]=round(statistics.median(n),3); srcs[col]=f"{src(fkey)}"+(f" (median of {len(n)} sources)" if len(n)>1 else "")
            elif text: new[col]=text[0]; srcs[col]=src(fkey)
        take("days_to_harvest",vals("days_to_maturity"),fkey="days_to_maturity"); take("days_to_germinate",vals("days_to_germination"),fkey="days_to_germination")
        take("planting_depth_in",vals("planting_depth_in"),fkey="planting_depth_in"); take("thin_to_in",vals("thin_to_in"),fkey="thin_to_in")
        take("spacing_in",vals("spacing_in"),fkey="spacing_in"); take("annual_perennial",None,texts("annual_perennial"),"annual_perennial")
        # derived: same plants per area -> fewer plants per bag when thin-to is wider; same bag yield
        if isinstance(new.get("thin_to_in"),float) and prof and "thin_to_in" in srcs and srcs["thin_to_in"].startswith("http"):
            bt=prof["values"].get("thin_to_in") or 0; bp=new.get("plants_per_bag"); by=new.get("est_yield_lb_per_plant")
            if bt>0 and isinstance(bp,float) and bp>0:
                nb=max(1,int(bp*(bt/new["thin_to_in"])**2+0.5)); new["plants_per_bag"]=float(nb); srcs["plants_per_bag"]=f"derived: base {bp:g} per bag x (base thin-to {bt:g} in / {new['thin_to_in']:g} in)^2, rounded"
                if isinstance(by,float): new["est_yield_lb_per_plant"]=round(by*bp/nb,3); srcs["est_yield_lb_per_plant"]=f"derived: base {by:g} lb/plant x {bp:g}/{nb} so the yield per bag stays the same"
        urls=", ".join(r["source_url"] for r in recs); dom=", ".join(sorted({r["vendor"]["domain"] for r in recs}))
        new["date_confidence"]=f"vendor listing ({dom}, {today})"+(f"; unlisted fields from '{base}'" if base else ""); srcs["date_confidence"]=urls
        ldrows={}
        for k,ci in inputs:
            c=v.getCellByPosition(ci,tr-1); x=new[k]
            if x is None: c.clearContents(1|2|4|16)
            elif isinstance(x,(int,float)): c.Value=x
            else: c.String=str(x)
            if srcs[k].startswith("inherited") and x is not None: c.CharColor=0xC55A11; c.CharPosture=uno.Enum("com.sun.star.awt.FontSlant","ITALIC")
            elif srcs[k].startswith(("http","derived")): c.CharPosture=uno.Enum("com.sun.star.awt.FontSlant","NONE")
        # Local data rows (replace any existing row for the same cell)
        ld=S.getByName("Local data"); existing_ld={}
        r=5
        while ld.getCellByPosition(0,r-1).String!="" or ld.getCellByPosition(1,r-1).String!="":
            existing_ld[(ld.getCellByPosition(0,r-1).String,ld.getCellByPosition(1,r-1).String,ld.getCellByPosition(2,r-1).String)]=r; r+=1
        for k,ci in inputs:
            x=new[k]
            if x is None: continue
            row=existing_ld.get(("Varieties",key,k)) or r
            if row==r: r+=1
            typ="num" if isinstance(x,(int,float)) else "text"
            for j,t in enumerate(["Varieties",key,k,repr(float(x)) if typ=="num" else str(x),typ,srcs[k],today]): ld.getCellByPosition(j,row-1).String=t
        found=[k for k,_ in inputs if srcs[k].startswith("http")]; der=[k for k,_ in inputs if srcs[k].startswith("derived")]; inh=[k for k,_ in inputs if srcs[k].startswith("inherited")]
        report+= [f"  from the page(s): {', '.join(found) or '-'}",f"  derived: {', '.join(der) or '-'}",f"  inherited from base (check these!): {', '.join(inh) or '-'}"]
        for rec in recs: report.append(f"  not found on {rec['source_url']}: {', '.join(rec['missing']) or '-'}")
        # conflicts between sources
        for k in ("days_to_maturity","days_to_germination","planting_depth_in","thin_to_in"):
            vv=vals(k)
            if len(vv)>1 and max(vv)!=min(vv): report.append(f"  sources disagree on {k}: {vv} (median used)")
    # docs
    co=S.getByName("Columns"); rm=S.getByName("Read me")
    if not any(co.getCellByPosition(0,i).String=="SEED VENDORS / SEED COSTS" for i in range(0,400)):
        cend=last_row_with(co,0,5)
        rows=[("SEED VENDORS / SEED COSTS","","Two data tabs filled by seed_ingest.py. Seed vendors: vendor, website, domain, shipping_or_location, notes, first_recorded, costs_recorded. Seed costs: observed_date, variety (a Varieties row), vendor (a Seed vendors row), sku, packet_label, seed_count, weight_g, price_usd, usd_per_1000_seeds, usd_per_oz, in_stock, source_url, notes, latest_for_vendor.","","One vendor per cost row; many cost rows per variety. Not printed in the report.")]
        for i,vals_ in enumerate(rows):
            co.copyRange(co.getCellByPosition(0,cend+i).CellAddress,co.getCellRangeByPosition(0,cend-1,4,cend-1).RangeAddress)
            for j,x in enumerate(vals_): co.getCellByPosition(j,cend+i).String=x
        end=last_row_with(rm,0,1); srcr=[i for i in range(0,300) if rm.getCellByPosition(0,i).String.startswith("LOCAL DATA, IN-GROUND")]
        if srcr:
            for a,b2 in ((srcr[0]+1,end+2),(srcr[0]+2,end+3)): rm.copyRange(rm.getCellRangeByName(f"A{b2}").CellAddress,rm.getCellRangeByName(f"A{a}").RangeAddress)
            rm.getCellRangeByName(f"A{end+2}").String="ADDING A VARIETY FROM A SEED-VENDOR PAGE (seed_ingest.py)"
            rm.getCellRangeByName(f"A{end+3}").String=("python3 seed_ingest.py fetch URL [URL...] reads the vendor pages into JSON records (what was found and what was not); python3 seed_ingest.py apply IN.ods OUT.ods record.json ... "
              "adds the vendor to Seed vendors, dated prices to Seed costs, and a new Varieties row: values from the page(s) first, then the generic row of the same crop, with each cell's source on the Local data tab. "
              "Check the 'inherited' fields: pages rarely give bag sizes, root depth, heat tolerance or yields. The new row has no Plantings yet; add planting rows (disabled) as you do for other crops.")
    doc.calculateAll(); doc.storeToURL("file://"+OUT,(pv("FilterName","calc8"),)); doc.close(True)
    print("\n".join(report)); print("saved",OUT)
def _need_workbook(path):
    """clear message instead of a traceback when the workbook path is wrong (paths are relative to the folder you run from)"""
    ap=os.path.abspath(path)
    if not path.lower().endswith(".ods"): sys.exit(f"{path!r} is not an .ods workbook.")
    if os.path.isfile(ap): return ap
    here=os.getcwd(); base=os.path.basename(path); near=[os.path.join(d,base) for d in (here,os.path.dirname(here),os.path.join(os.path.dirname(here),"plan")) if os.path.isfile(os.path.join(d,base))]
    other=sorted(f for f in os.listdir(here) if f.lower().endswith(".ods") and not f.startswith("."))[:5]
    sys.exit(f"Workbook not found: {ap}\n(you are in {here}; relative paths start there.)"+(f"\nDid you mean: {near[0]}" if near else "")+(f"\n.ods files in this folder: {', '.join(other)}" if other else "\nThere are no .ods files in this folder - give the path, e.g.  ../garden_plan_2027.ods"))
def _session(wb,fn):
    """open a private headless LibreOffice, run fn(doc-path-in, doc-path-out) and replace wb in place (backup kept)"""
    import shutil,socket,subprocess,tempfile
    if not shutil.which("soffice"): sys.exit("soffice not found: install libreoffice-calc")
    IN=_need_workbook(wb); OUT=os.path.join(os.path.dirname(IN),"."+os.path.basename(IN)+".ingest-tmp.ods")
    lock=os.path.join(os.path.dirname(IN),".~lock."+os.path.basename(IN)+"#")
    if os.path.exists(lock): sys.exit(f"{IN} looks open in LibreOffice (found {lock}). Close it first, then rerun.")
    s_=socket.socket(); s_.bind(("localhost",0)); PORT=s_.getsockname()[1]; s_.close(); os.environ["GARDEN_UNO_PORT"]=str(PORT)
    prof=tempfile.mkdtemp(prefix="garden_lo_profile_")
    lo=subprocess.Popen(["soffice","-env:UserInstallation=file://"+prof,"--headless","--invisible","--norestore","--nologo",f"--accept=socket,host=localhost,port={PORT};urp;"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try: socket.create_connection(("localhost",PORT),1).close(); break
            except OSError: time.sleep(1)
        else: sys.exit("LibreOffice did not start")
        time.sleep(2); changed=fn(IN,OUT)
        if changed:
            bak=IN[:-4]+".before-ingest.ods"; shutil.copy2(IN,bak); os.replace(OUT,IN); print(f"updated {IN} in place (previous version kept as {bak})")
        else: print("nothing changed; workbook left as it was")
    finally:
        if os.path.exists(OUT): os.remove(OUT)
        for _f in (lock,os.path.join(os.path.dirname(IN),".~lock."+os.path.basename(OUT)+"#")):
            if os.path.exists(_f): os.remove(_f)
        lo.terminate()
        try: lo.wait(10)
        except Exception: lo.kill()
        shutil.rmtree(prof,ignore_errors=True)
def _fill(IN,OUT,only,crop_over,all_rows):
    from gp_common import connect,load_doc,header_map,last_row_with,pv,uno
    d=connect(); doc=load_doc(d,IN); S=doc.Sheets; today=datetime.date.today().isoformat()
    for need in ("Varieties","Local data"):
        if not S.hasByName(need): sys.exit(f"workbook has no '{need}' tab")
    v=S.getByName("Varieties"); H=header_map(v,4); last=last_row_with(v,0,5); keys={v.getCellByPosition(0,r-1).String:r for r in range(5,last+1)}
    inputs=[(k,i[1]) for k,i in H.items() if k not in("variety","plantings","bags_enabled")]
    ld=S.getByName("Local data"); LD={}; r=5
    while ld.getCellByPosition(0,r-1).String!="" or ld.getCellByPosition(1,r-1).String!="":
        LD[(ld.getCellByPosition(0,r-1).String,ld.getCellByPosition(1,r-1).String,ld.getCellByPosition(2,r-1).String)]=r; r+=1
    nxt=r; urls={}
    if S.hasByName("Seed costs"):
        sc=S.getByName("Seed costs")
        for rr in range(5,last_row_with(sc,0,5)+1):
            urls.setdefault(sc.getCellByPosition(1,rr-1).String,set()).add(sc.getCellByPosition(11,rr-1).String)
    todo=[k for k in keys if (only and k==only) or (not only and (all_rows or v.getCellByPosition(H["date_confidence"][1],keys[k]-1).String.startswith("vendor listing")))]
    if only and only not in keys: sys.exit(f"no Varieties row named {only!r}")
    changed=False; ORG=0xC55A11
    for key in todo:
        rr=keys[key]; cands=cand_texts(key,"",sorted(urls.get(key,[])),extra=crop_over)
        rs=resolve_profile(cands,keys,exclude=key)
        if not rs: print(f"{key}: no generic profile found (tried: {', '.join(c for c in cands[:6])}). Use --crop \"Carrot\" or add the crop to crop_reference.json"); continue
        if rs[0]=="row": 
            vals={k:(lambda c:(c.Value if c.Type.value=="VALUE" else (c.String or None)))(v.getCellByPosition(ci,keys[rs[1]]-1)) for k,ci in inputs}; pname=rs[1]; kind="workbook row"; why=f"inherited from '{pname}' (generic estimate, not on the page)"
        else: vals=dict(rs[2]); pname=rs[1]; kind="crop_reference.json"; why=f"inherited from generic reference '{pname}' (general horticultural estimate for zone 8b, unverified)"
        filled=[]; still=[]
        for k,ci in inputs:
            c=v.getCellByPosition(ci,rr-1)
            if c.Type.value!="EMPTY" and c.String!="": continue
            x=vals.get(k)
            if x is None:
                if k not in("indoor_lead_days",): still.append(k)
                continue
            if isinstance(x,(int,float)): c.Value=x
            else: c.String=str(x)
            c.CharColor=ORG; c.CharPosture=uno.Enum("com.sun.star.awt.FontSlant","ITALIC"); filled.append(k)
            row=LD.get(("Varieties",key,k)) or nxt
            if row==nxt: nxt+=1
            for j,t in enumerate(["Varieties",key,k,repr(float(x)) if isinstance(x,(int,float)) else str(x),"num" if isinstance(x,(int,float)) else "text",why,today]): ld.getCellByPosition(j,row-1).String=t
        dc=v.getCellByPosition(H["date_confidence"][1],rr-1)
        if filled and "inherited" not in dc.String and "generic" not in dc.String: dc.String=(dc.String+"; " if dc.String else "")+f"blanks filled from {kind} '{pname}' (unverified)"
        if filled: changed=True
        print(f"{key}: {len(filled)} blank(s) filled from {kind} '{pname}'"+(f"; still blank: {', '.join(still)}" if still else ""))
    if changed: doc.calculateAll(); doc.storeToURL("file://"+OUT,(pv("FilterName","calc8"),))
    doc.close(True); return changed
def cmd_fill(args):
    """fill WORKBOOK.ods [--variety NAME] [--crop CROP] [--all-rows]: fill BLANK Varieties cells from the generic profile (never overwrites a value)"""
    only=crop=None; allr=False; rest=[]; i=0
    while i<len(args):
        if args[i]=="--variety": only=args[i+1]; i+=2
        elif args[i]=="--crop": crop=args[i+1]; i+=2
        elif args[i]=="--all-rows": allr=True; i+=1
        else: rest.append(args[i]); i+=1
    if len(rest)!=1: sys.exit(cmd_fill.__doc__)
    _session(rest[0],lambda IN,OUT:_fill(IN,OUT,only,crop,allr))
def _rename(IN,OUT,old,new):
    from gp_common import connect,load_doc,last_row_with,pv
    d=connect(); doc=load_doc(d,IN); S=doc.Sheets; n=0
    v=S.getByName("Varieties"); last=last_row_with(v,0,5); names=[v.getCellByPosition(0,r-1).String for r in range(5,last+1)]
    if old not in names: sys.exit(f"no Varieties row named {old!r}")
    if new in names: sys.exit(f"a Varieties row named {new!r} already exists")
    for sn,col in (("Varieties",0),("Seed costs",1),("Market Prices",0),("Local data",1)):
        if not S.hasByName(sn): continue
        sh=S.getByName(sn)
        for r in range(5,last_row_with(sh,0,5)+5):
            c=sh.getCellByPosition(col,r-1)
            if c.String==old and (sn!="Local data" or sh.getCellByPosition(0,r-1).String=="Varieties"): c.String=new; n+=1
    doc.calculateAll(); doc.storeToURL("file://"+OUT,(pv("FilterName","calc8"),)); doc.close(True); print(f"renamed {old!r} -> {new!r} in {n} cell(s) (Varieties, Seed costs, Market Prices, Local data). Plantings rows that referred to the old name must be renamed by hand."); return True
def cmd_rename(args):
    """rename WORKBOOK.ods "old variety name" "new variety name"  (updates Varieties, Seed costs, Market Prices, Local data)"""
    if len(args)!=3: sys.exit(cmd_rename.__doc__)
    _session(args[0],lambda IN,OUT:_rename(IN,OUT,args[1],args[2]))
def cmd_add(args):
    """add URL [URL...] --workbook W.ods [--name N] [--base B] [--update] [--render] [--sleep S] [--out DIR]: fetch, then apply in place"""
    wb=None; fa=[]; aa=[]; i=0
    while i<len(args):
        a=args[i]
        if a=="--workbook": wb=args[i+1]; i+=2
        elif a in("--name","--base"): aa+=[a,args[i+1]]; i+=2
        elif a=="--update": aa.append(a); i+=1
        else: fa.append(a); i+=1
    if not wb: sys.exit("add needs --workbook W.ods")
    paths=fetch_records(fa)
    if not paths: sys.exit("nothing fetched")
    cmd_apply([wb]+paths+aa)
if __name__=="__main__":
    if len(sys.argv)<2 or sys.argv[1] not in("fetch","apply","add","fill","rename"): sys.exit(__doc__)
    {"fetch":cmd_fetch,"apply":cmd_apply,"add":cmd_add,"fill":cmd_fill,"rename":cmd_rename}[sys.argv[1]](sys.argv[2:])
