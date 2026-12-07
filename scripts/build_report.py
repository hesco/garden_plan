#!/usr/bin/env python3
"""One-command build of the garden-plan report.
usage: python3 build_report.py garden_plan.ods OUTDIR [PHOTODIR]   (run fetch_photos.py first for the photos)
  0. local_data.py setup + capture, add_market_prices.py, add_fm_placeholder.py, local_data.py apply
     (the workbook must already have the Varieties/Plantings layout: `garden sheet build` makes one)
  1b. make_images.py + insert_images.py - per-variety harvest charts + plant photos, stored on a 'Plant images' tab (not printed)
  2. print_setup.py    - print areas, repeating headings, page setup; exports the workbook pages to PDF
  3. build_appendix.py - one page per enabled variety
  4. merges the PDFs and adds bookmarks
Writes OUTDIR/garden_plan_YEAR.ods (print-ready workbook) and OUTDIR/garden_plan_YEAR_report.pdf; YEAR from the
workbook's name (garden_plan_2028.ods -> 2028; 2027 for any other name), passed to the stages as GARDEN_PLAN_YEAR (#32).
Needs LibreOffice (soffice), pandas+odfpy, playwright/chromium, pypdf."""
import sys,os,subprocess,time,socket,json,re
if not os.environ.get("GARDEN_LEGACY_WARNED"):
    print("DEPRECATED: build_report.py is the legacy LibreOffice report pipeline and will be removed one release "
          "after the new renderer (#56 phase 6). Use `garden report build`, which needs no LibreOffice.", file=sys.stderr)
from pypdf import PdfReader,PdfWriter
HERE=os.path.dirname(os.path.abspath(__file__))
IN=os.path.abspath(sys.argv[1]); OUT=os.path.abspath(sys.argv[2]); os.makedirs(OUT,exist_ok=True)
_year_in_name=re.search(r"garden_plan_(\d{4})\.ods$",os.path.basename(IN))
YEAR=_year_in_name.group(1) if _year_in_name else "2027"
os.environ["GARDEN_PLAN_YEAR"]=YEAR
S2=os.path.join(OUT,"_stage2.ods"); S1M=os.path.join(OUT,"_stage1m.ods"); S1P=os.path.join(OUT,"_stage1p.ods"); SL0=os.path.join(OUT,"_stagel0.ods"); SL1=os.path.join(OUT,"_stagel1.ods"); SL2=os.path.join(OUT,"_stagel2.ods"); IMG=os.path.join(OUT,"_images"); ODS=os.path.join(OUT,"garden_plan_%s.ods"%YEAR)
def _njpg(d): return sum(f.lower().endswith((".jpg",".jpeg",".png")) for _,_,fs in os.walk(d) for f in fs) if os.path.isdir(d) else 0
if len(sys.argv)>3: PHOTOS=os.path.abspath(sys.argv[3])
else:   # same default as fetch_photos.py: 'photos' next to the .ods; also tries the old location and the current folder
    cands=[os.path.join(os.path.dirname(IN),"photos"),os.path.abspath("photos"),os.path.join(HERE,"..","photos")]
    PHOTOS=os.path.abspath(next((c for c in cands if _njpg(c)),cands[0]))
print("photos folder:",PHOTOS,"->",_njpg(PHOTOS),"photo files")
if not _njpg(PHOTOS): print("WARNING: no photos found there; pass the folder as the 3rd argument if fetch_photos.py wrote elsewhere")
WB=os.path.join(OUT,"_workbook.pdf"); APP=os.path.join(OUT,"_appendix.pdf"); PDF=os.path.join(OUT,"garden_plan_%s_report.pdf"%YEAR)
import shutil,tempfile
if not shutil.which("soffice"): sys.exit("soffice not found: install libreoffice-calc")
try: import uno  # noqa
except ImportError: sys.exit("python3 cannot import 'uno': install python3-uno (and run with the system python3, or a venv made with --system-site-packages)")
def free_port():
    s=socket.socket(); s.bind(("localhost",0)); p=s.getsockname()[1]; s.close(); return p
PORT=free_port(); os.environ["GARDEN_UNO_PORT"]=str(PORT)
PROFILE=tempfile.mkdtemp(prefix="garden_lo_profile_")     # private profile: cannot clash with a running LibreOffice window
def up():
    try: socket.create_connection(("localhost",PORT),1).close(); return True
    except OSError: return False
_need=["gp_common","add_market_prices","add_fm_placeholder","local_data","build_front","stamp_pages","make_images","insert_images","print_setup","build_appendix"]
_miss=[n+".py" for n in _need if not os.path.exists(os.path.join(HERE,n+".py"))]
if _miss: sys.exit("These scripts must sit in the same folder as build_report.py but are missing: "+", ".join(_miss))
import glob
for _l in glob.glob(os.path.join(OUT,'.~lock.*#')):
    try: os.remove(_l)
    except OSError: pass
lo=subprocess.Popen(["soffice","-env:UserInstallation=file://"+PROFILE,"--headless","--invisible","--norestore","--nologo",f"--accept=socket,host=localhost,port={PORT};urp;"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
for _ in range(60):
    if up(): break
    time.sleep(1)
else: sys.exit("LibreOffice did not start")
time.sleep(2)
def run(*arguments, tries=3):
    """Run one stage. LibreOffice's Python bridge sometimes crashes a script as it exits (SIGSEGV), after its work
    is saved; the stages are idempotent, so a crashed stage is simply run again (up to 3 times)."""
    import signal
    for attempt in range(1, tries + 1):
        result = subprocess.run([sys.executable, *arguments])
        if result.returncode == 0:
            return
        crashed = result.returncode == -signal.SIGSEGV
        if not crashed or attempt == tries:
            raise subprocess.CalledProcessError(result.returncode, [sys.executable, *arguments])
        print("   %s crashed (SIGSEGV, a known LibreOffice-bridge fault); running it again (%d/%d)"
              % (os.path.basename(arguments[0]), attempt + 1, tries))
try:
    run(os.path.join(HERE,"local_data.py"),"setup",IN,SL0)
    run(os.path.join(HERE,"local_data.py"),"capture",SL0,SL1)
    run(os.path.join(HERE,"add_market_prices.py"),SL1,S1M)
    run(os.path.join(HERE,"add_fm_placeholder.py"),S1M,S1P)
    run(os.path.join(HERE,"local_data.py"),"apply",S1P,SL2)
    run(os.path.join(HERE,"make_images.py"),SL2,IMG)
    run(os.path.join(HERE,"insert_images.py"),SL2,S2,IMG,PHOTOS)
    run(os.path.join(HERE,"print_setup.py"),S2,ODS,WB)
finally:
    lo.terminate()
    try: lo.wait(20)
    except Exception: lo.kill()
    shutil.rmtree(PROFILE,ignore_errors=True)
wbr=PdfReader(WB); n=len(wbr.pages)
# which workbook pages belong to which sheet (from the footer's centre text, the last such text on the page)
seen={}
for i,pg in enumerate(wbr.pages):
    t=pg.extract_text() or ""
    ms=re.findall(YEAR+r" Grow-Bag Garden Plan\s*(?:Appendix [A-E]\s*\W?\s*)?(Read me|Columns|Settings|Plantings|Plan|Weekly|Budget)\b",t)
    if ms and ms[-1] not in seen: seen[ms[-1]]=i
starts=sorted(seen.items(),key=lambda x:x[1])
rng_={nm:(st,(starts[j+1][1] if j+1<len(starts) else n)) for j,(nm,st) in enumerate(starts)}
PLN="Plantings" if "Plantings" in rng_ else "Plan"
# report order: cover, contents, Budget (tables + charts), Settings, Appendix A (varieties), B Read me, C Columns, D Plantings, E Weekly
FRONT=2; bud=rng_.get("Budget",(0,0)); nb=bud[1]-bud[0]; stg=rng_.get("Settings",(0,0)); ns=stg[1]-stg[0]
APP_INDEX=FRONT+nb+ns+1                   # report page of the appendix index
run(os.path.join(HERE,"build_appendix.py"),ODS,APP,str(APP_INDEX+1),os.path.join(OUT,"_appendix.json"),IMG,PHOTOS)
idx=json.load(open(os.path.join(OUT,"_appendix.json"))); na=len(PdfReader(APP).pages)
LETTERED=[("Read me","B","Read me: how the workbook works, assumptions and change notes"),
          ("Columns","C","Column guide: every column on Plantings and Varieties"),
          (PLN,"D","Plantings: every planting step, enabled and recommended-but-disabled"),
          ("Weekly","E","Weekly summary: bags in use, plantings in harvest and projected harvest by week")]
lettered=[x for x in LETTERED if x[0] in rng_]
sections=[]; pos=FRONT+1
if nb: sections.append({"title":"Budget and charts","desc":"Budget summary tables and the weekly charts: bags in use, plantings in harvest, projected harvest","page":pos}); pos+=nb
if ns: sections.append({"title":"Settings","desc":"Frost and anchor dates, grow-bag prices","page":pos}); pos+=ns
sections.append({"title":"Appendix A: Variety summaries","desc":f"One page per variety with an enabled planting ({len(idx)} varieties): photos, anticipated harvest and its plantings","page":APP_INDEX}); pos+=na
order=[]
for nm,letter,desc in lettered:
    t,_,d=desc.partition(": ")
    sections.append({"title":f"Appendix {letter}: {t}","desc":d,"page":pos}); order.append((f"Appendix {letter}: {t}",pos)); pos+=rng_[nm][1]-rng_[nm][0]
total=pos-1
json.dump({"sections":sections,"varieties":[{"crop":x["crop"],"page":x["page"]} for x in idx]},open(os.path.join(OUT,"_sections.json"),"w"))
FRONTPDF=os.path.join(OUT,"_front.pdf")
run(os.path.join(HERE,"build_front.py"),ODS,FRONTPDF,os.path.join(OUT,"_sections.json"))
w=PdfWriter()
def add(reader,a_,b_):
    for i in range(a_,b_): w.add_page(reader.pages[i])
add(PdfReader(FRONTPDF),0,2); add(wbr,bud[0],bud[1]); add(wbr,stg[0],stg[1]); add(PdfReader(APP),0,na)
for nm,_,_ in lettered: add(wbr,*rng_[nm])
assert len(w.pages)==total,(len(w.pages),total)
tmpall=os.path.join(OUT,"_all.pdf"); w.write(tmpall)
from stamp_pages import stamp
# sheets printed by LibreOffice carry their own footer (left + centre); line the page number up with it
pos_=[(36,14)]*FRONT+[(85,36)]*(nb+ns)+[(36,14)]*na+[(85,36)]*sum(rng_[nm][1]-rng_[nm][0] for nm,_,_ in lettered)
w=stamp(tmpall,tmpall,skip_first=True,pos=pos_)
w.add_outline_item("Cover",0); w.add_outline_item("Contents",1)
if nb: w.add_outline_item("Budget and charts",FRONT)
if ns: w.add_outline_item("Settings",FRONT+nb)
root=w.add_outline_item("Appendix A: Variety summaries",APP_INDEX-1)
for x in idx: w.add_outline_item(x["crop"],x["page"]-1,parent=root)
for nm,pp in order: w.add_outline_item(nm,pp-1)
w.add_metadata({"/Title":YEAR+" Grow-Bag Garden Plan report","/Creator":"garden plan build_report.py"})
w.write(PDF)
for f in (S1M,S1P,SL0,SL1,SL2,S2,WB,APP,FRONTPDF,tmpall,os.path.join(OUT,"_appendix.json"),os.path.join(OUT,"_sections.json")): os.remove(f)
shutil.rmtree(IMG,ignore_errors=True)
print("pages",len(PdfReader(PDF).pages),"| sections",[(s["title"],s["page"]) for s in sections])
