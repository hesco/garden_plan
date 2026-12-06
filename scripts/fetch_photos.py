#!/usr/bin/env python3
"""Fetch identification photos for each crop that has an enabled planting: young seedling, mature plant, edible part.
Source: Wikimedia Commons (open licences only: CC0, public domain, CC BY, CC BY-SA). Needs internet; stdlib only.
usage: python3 fetch_photos.py garden_plan.ods [PHOTODIR] [--sleep SECONDS]
  default PHOTODIR = a 'photos' folder next to the .ods; --sleep is the pause before every request (default 5).
  On HTTP 429 the script waits (Retry-After if given, else doubling from 4x the sleep) and retries up to 6 times.
Result: PHOTODIR/<crop_slug>/{seedling,plant,edible}.jpg and PHOTODIR/credits.json (author + licence + page URL for each).
Only MISSING photos are ever searched for; present ones cost nothing (no request, no pause).
To swap one: delete that file and rerun. The script remembers the rejected image and offers the next-best candidate,
leaving every other photo untouched. To use your own photo, save it as seedling/plant/edible .jpg/.jpeg/.png in the crop folder.
--only TEXT limits the run to crops whose name contains TEXT. Always eyeball the results: image search can return a wrong species."""
import sys,os,re,json,time,argparse,urllib.request,urllib.parse,urllib.error
import pandas as pd
ap=argparse.ArgumentParser(); ap.add_argument("ods"); ap.add_argument("photodir",nargs="?"); ap.add_argument("--only",help="only handle crops whose name contains this text"); ap.add_argument("--sleep",type=float,default=5.0,help="seconds to pause before each request (default 5)")
A=ap.parse_args(); IN=A.ods; SLEEP=A.sleep; HERE=os.path.dirname(os.path.abspath(__file__))
OUT=os.path.abspath(A.photodir) if A.photodir else os.path.join(os.path.dirname(os.path.abspath(IN)),"photos")   # default: a photos folder next to the .ods; os.makedirs(OUT,exist_ok=True)
_last=[0.0]
def get(req,timeout=60):
    """Every network request goes through here: enforces the pause and backs off on 429/503."""
    for attempt in range(7):
        wait=SLEEP-(time.time()-_last[0])
        if wait>0: time.sleep(wait)
        _last[0]=time.time()
        try: return urllib.request.urlopen(req,timeout=timeout).read()
        except urllib.error.HTTPError as e:
            if e.code not in (429,503) or attempt==6: raise
            ra=e.headers.get("Retry-After"); back=float(ra) if ra and ra.isdigit() else max(4*SLEEP,5)*2**attempt
            print(f"  HTTP {e.code}: waiting {back:.0f}s then retrying ({attempt+1}/6)"); time.sleep(back); _last[0]=time.time()
UA={"User-Agent":"garden-plan-photo-fetch/1.0 (personal use)"}
OK=re.compile(r"^(CC0|Public domain|PD|CC[ -]BY(-SA)?[ -]?\d?\.?\d?)",re.I)
def slug(s): return re.sub(r'[^a-z0-9]+','_',s.lower()).strip('_')[:60]
def api(**kw):
    q=urllib.parse.urlencode(dict(format="json",**kw))
    return json.loads(get(urllib.request.Request("https://commons.wikimedia.org/w/api.php?"+q,headers=UA),30))
SHEET='Plantings' if 'Plantings' in pd.ExcelFile(IN,engine='odf').sheet_names else 'Plan'
raw=pd.read_excel(IN,engine='odf',sheet_name=SHEET,header=None)
h=int(raw.index[raw.iloc[:,0]=='species_variety'][0])
p=pd.read_excel(IN,engine='odf',sheet_name=SHEET,header=h); p=p[p.species_variety.notna()]
crops=sorted(p[p.bags_to_plant>0].species_variety.str.split(' — ').str[0].unique())
def term(c):   # "Tomato (variety TBD)" -> "tomato"; "Asparagus crowns" -> "asparagus"
    c=re.sub(r"\(.*?\)|'.*?'","",c); c=re.sub(r"\b(crowns?|cloves?|bulbs?|sets?|slips?|seed|starts?|TBD)\b","",c,flags=re.I); return " ".join(c.split()).lower()
QUERIES={"seedling":["{t} seedling first true leaves","{t} young plant seedling"],
         "plant":["{t} plant growing","{t} plant"],
         "edible":["{t} harvest","{t} fruit","{t} edible"]}
credits=json.load(open(os.path.join(OUT,"credits.json"))) if os.path.exists(os.path.join(OUT,"credits.json")) else {}
def find(q,skip=()):
    r=api(action="query",generator="search",gsrsearch=q+" filetype:bitmap",gsrnamespace=6,gsrlimit=25,prop="imageinfo",iiprop="url|extmetadata|mime",iiurlwidth=900)
    for pg in sorted(r.get("query",{}).get("pages",{}).values(),key=lambda x:x.get("index",99)):
        ii=(pg.get("imageinfo") or [{}])[0]; md=ii.get("extmetadata",{})
        lic=md.get("LicenseShortName",{}).get("value","")
        if ii.get("mime")=="image/jpeg" and OK.match(lic) and ii.get("thumburl") and pg["title"] not in skip:
            strip=lambda s:re.sub("<.*?>","",s or "")
            return ii["thumburl"],{"title":pg["title"],"license":lic,"author":strip(md.get("Artist",{}).get("value","")),"page":ii.get("descriptionurl")}
EXT=(".jpg",".jpeg",".png")
def have(d,kind): return any(os.path.exists(os.path.join(d,kind+e)) for e in EXT)
rej=credits.setdefault("_rejected",{})
for key in [k for k in credits if k!="_rejected"]:      # a credited photo that was deleted = rejected; remember it
    if not have(os.path.join(OUT,os.path.dirname(key)),os.path.basename(key)):
        rej.setdefault(key,[]).append(credits.pop(key)["title"]); print("rejected earlier pick for",key)
    elif not os.path.exists(os.path.join(OUT,key+".jpg")): credits.pop(key)   # replaced by your own file: drop the old credit
for crop in crops:
    if A.only and A.only.lower() not in crop.lower(): continue
    d=os.path.join(OUT,slug(crop)); t=term(crop)
    for kind,qs in QUERIES.items():
        if have(d,kind): continue
        os.makedirs(d,exist_ok=True); f=os.path.join(d,kind+".jpg"); key=f"{slug(crop)}/{kind}"
        used={v["title"] for k,v in credits.items() if k!="_rejected" and k.startswith(slug(crop)+"/")}
        skip=set(rej.get(key,[]))|used
        for q in qs:
            try: hit=find(q.format(t=t),skip)
            except Exception as ex: print("  search failed:",crop,kind,ex); hit=None
            if hit:
                try: open(f,"wb").write(get(urllib.request.Request(hit[0],headers=UA)))
                except Exception as ex: print("  download failed:",crop,kind,ex); continue
                credits[key]=hit[1]; print("ok  ",crop,kind,"-",hit[1]["title"]); break
        else: print("none",crop,kind)
        json.dump(credits,open(os.path.join(OUT,"credits.json"),"w"),indent=1)
json.dump(credits,open(os.path.join(OUT,"credits.json"),"w"),indent=1)
n=sum(have(os.path.join(OUT,slug(c)),k) for c in crops for k in QUERIES)
print(f"{n} of {len(crops)*3} photos present in {OUT}")
if n<len(crops)*3: print("Some are missing (see 'none'/'failed' lines above); rerun to fill the gaps - existing files are kept.")
print("Next: python3 build_report.py",IN,"OUTDIR",OUT)
