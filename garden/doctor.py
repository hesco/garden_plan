"""`garden doctor`: check this installation and the data. Each line is ok, WARN (something will not work, say
what) or FAIL (fix this first). Exit 0 when nothing failed, 4 when something did.

Python environment: garden runs from a virtualenv made with --system-site-packages, because LibreOffice's `uno`
module comes from the system Python (python3-uno) and cannot be pip-installed."""
import dataclasses, importlib, importlib.util, os, shutil, subprocess, sys
from . import schema, db, textio, check as checks
from .cli import OK, PROBLEMS, check_link

TARGET, NAME, HELP = "doctor", None, "check the installation and the data"
REPORT_MODULES = ["pypdf", "matplotlib", "playwright"]          # garden report build
LEGACY_REPORT_MODULES = ["pandas", "odf"]                          # only for --legacy


def add_arguments(p):
    p.add_argument("--quick", action="store_true", help="skip the slow checks (LibreOffice version, Chromium)")
    p.add_argument("--fix-link", action="store_true",
                   help="create or repair the `garden` command link first (also when there is no garden yet)")


@dataclasses.dataclass
class Finding:
    level: str                  # "ok", "warn" (something will not work) or "fail" (fix this first)
    text: str
    how_to_fix: str = None


class Findings(list):
    """The checks' results, as data: a GUI shows them its own way; `run` prints them."""

    def ok(self, text, how_to_fix=None):
        self.append(Finding("ok", text))

    def warn(self, text, how_to_fix=None):
        self.append(Finding("warn", text, how_to_fix))

    def fail(self, text, how_to_fix=None):
        self.append(Finding("fail", text, how_to_fix))


def diagnose(data_dir=None, quick=False):
    """Every check, in order: [Finding]. No printing, no prompts."""
    findings = Findings()
    _python(findings)
    _libreoffice(findings, quick)
    _report_tools(findings, quick)
    _places(findings, data_dir)
    _workspace_git(findings, data_dir)
    _data(findings, data_dir)
    return findings


def in_virtualenv():
    return sys.prefix != getattr(sys, "base_prefix", sys.prefix) or bool(os.environ.get("VIRTUAL_ENV"))


def venv_system_site_packages():
    """True/False from pyvenv.cfg, None when it cannot be read."""
    cfg = os.path.join(sys.prefix, "pyvenv.cfg")
    try:
        with open(cfg, encoding="utf-8") as venv_config:
            for line in venv_config:
                k, _, v = line.partition("=")
                if k.strip() == "include-system-site-packages":
                    return v.strip().lower() == "true"
    except OSError:
        return None
    return False


def _python(r):
    v = sys.version_info
    (r.ok if v >= (3, 9) else r.fail)("Python %d.%d.%d at %s" % (v[0], v[1], v[2], sys.executable),
                                       None if v >= (3, 9) else "garden needs Python 3.9 or newer")
    from . import launcher
    packaged = launcher.is_package_managed(launcher.command())
    if packaged:
        r.ok("installed by a package manager (%s)" % os.path.dirname(os.path.abspath(__file__)))
    elif in_virtualenv():
        r.ok("running inside a virtualenv (%s)" % sys.prefix)
        ssp = venv_system_site_packages()
        if ssp is False:
            r.fail("the virtualenv cannot see system packages, so python3-uno (LibreOffice) is out of reach",
                   "recreate it: python3 -m venv --system-site-packages .venv && . .venv/bin/activate && pip install -e .")
        elif ssp:
            r.ok("virtualenv includes system site-packages (needed for python3-uno)")
    else:
        r.fail("not running inside a virtualenv (sys.prefix is %s)" % sys.prefix,
               "python3 -m venv --system-site-packages .venv && . .venv/bin/activate && pip install -e .")
    if in_virtualenv() or packaged:
        for level, text, how in launcher.findings(launcher.survey()):
            (r.ok if level == "ok" else r.warn)("the garden command: " + text, how)
    try:
        from importlib.metadata import distribution
        d = distribution("garden")
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        r.ok("garden %s installed in this environment" % d.version)
        direct = d.read_text("direct_url.json") or ""
        if direct and "file://" in direct and here not in direct and not packaged:
            r.warn("the installed garden points at another checkout: %s" % direct.strip(), "pip install -e . from this checkout")
    except Exception:
        r.warn("garden is not installed in this environment (python3 -m garden still works)", "pip install -e .")
    from .version import describe
    git = shutil.which("git")
    if git:
        r.ok("version %s (git describe --tags)" % describe())
    else:
        r.warn("git not found: no version from tags, no `garden save`", "sudo apt install git")


def _libreoffice(r, quick):
    so = shutil.which("soffice")
    if not so:
        r.warn("LibreOffice (soffice) not found: `garden sheet build|template` and `report build --legacy` need it",
               "sudo apt install libreoffice-calc python3-uno")
    elif quick:
        r.ok("LibreOffice at %s" % so)
    else:
        try:
            v = subprocess.run([so, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
            r.ok("LibreOffice: %s" % (v.splitlines()[0] if v else so))
        except (OSError, subprocess.SubprocessError) as e:
            r.warn("soffice did not answer --version (%s)" % e)
    try:
        import uno  # noqa: F401
        r.ok("python3-uno importable")
    except ImportError:
        hint = ("this Python is %s; python3-uno belongs to the system Python (try /usr/bin/python3 -m venv "
                "--system-site-packages)" % sys.executable)
        r.warn("python3-uno is not importable: `garden sheet build|template` and `report build --legacy` need it", hint)


def _report_tools(r, quick):
    missing = []
    for m in REPORT_MODULES:
        try:
            importlib.import_module(m)
        except Exception:
            missing.append(m)
    if missing:
        r.warn("report modules missing: %s (garden data/plant/sheet work without them)" % ", ".join(missing),
               "sudo apt install python3-pypdf python3-matplotlib; pip install playwright")
    else:
        r.ok("report modules: %s" % ", ".join(REPORT_MODULES))
    legacy_missing = [name for name in LEGACY_REPORT_MODULES if importlib.util.find_spec(name) is None]
    if legacy_missing:
        r.ok("legacy report modules missing: %s (only `report build --legacy` needs them)" % ", ".join(legacy_missing))
    if "playwright" not in missing and not quick:
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                path = p.chromium.executable_path
            (r.ok if os.path.exists(path) else r.warn)("Chromium for Playwright: %s" % path,
                                                       None if os.path.exists(path) else "python3 -m playwright install chromium")
        except Exception as e:
            r.warn("Playwright cannot locate Chromium (%s)" % str(e).splitlines()[0][:120],
                   "python3 -m playwright install chromium")


def _places(r, data_dir):
    from . import paths
    data, ws, how = paths.resolve(data_dir)
    r.ok("platform %s; program in %s" % (paths.system(), paths.code_root()))
    r.ok("data folder %s, chosen by %s" % (data, how))
    if ws:
        try:
            from . import config
            config.read(os.path.join(ws, paths.CONFIG_NAME))
            r.ok("garden %s (garden.toml readable)" % ws)
        except Exception as e:
            r.fail("garden.toml in %s cannot be read: %s" % (ws, e), "fix the file, or `garden config show` to see it")
    else:
        r.warn("no garden.toml for this data folder",
               "`garden init` creates a garden; `garden config paths` shows where garden looks")


def _workspace_git(r, data_dir):
    """Is the garden versioned (#24): its own repository, uncommitted work, a remote ahead or behind."""
    from . import config, gitrepo, paths
    data, workspace, _ = paths.resolve(data_dir)
    if not workspace:
        return
    if not gitrepo.available():
        r.warn("git is not installed: `garden save` archives your plan instead of committing it", "sudo apt install git")
        return
    settings = config.read(os.path.join(workspace, paths.CONFIG_NAME))
    if config.get(settings, "save.git", True) is False:
        r.ok("garden not versioned in git ([save] git = false); `garden save` archives your plan")
        return
    state = gitrepo.status(workspace)
    if not state["repository"]:
        if os.path.isdir(os.path.join(data, "local", ".git")):
            r.ok("your plan is versioned in %s (garden save --init-local)" % os.path.join(data, "local"))
        else:
            r.warn("the garden %s is not a git repository: `garden save` archives your plan" % workspace,
                   "git -C %s init, then garden save (or [save] git = false to keep archiving)" % workspace)
        return
    text = "garden is a git repository (branch %s)" % state["branch"]
    if state["changes"]:
        r.warn("%s with %d uncommitted change(s)" % (text, state["changes"]), "garden save")
    else:
        r.ok(text + ", all saved")
    push_wanted = config.get(settings, "save.push", False)
    remote = config.get(settings, "save.remote", "origin")
    if push_wanted and remote not in state["remotes"]:
        r.warn("[save] push is on but there is no remote %r" % remote, "git -C %s remote add %s URL" % (workspace, remote))
    if state["behind"]:
        r.warn("%d commit(s) on the remote that you do not have (as of the last fetch)" % state["behind"],
               "git -C %s pull --rebase" % workspace)
    if state["ahead"]:
        (r.warn if push_wanted else r.ok)("%d commit(s) not pushed yet" % state["ahead"],
                                          "garden save pushes when [save] push = true; or git push")


def _data(r, data_dir):
    root = db.data_dir(data_dir)
    if not os.path.isdir(root):
        r.warn("no data directory at %s" % root, "run garden from your checkout, or pass --data-dir")
        return
    r.ok("data directory %s" % root)
    man = textio.read_manifest(root)
    if man is None:
        r.warn("no text dump (data/manifest.json)", "garden data import-ods WORKBOOK.ods, then garden data dump")
    elif man.get("schema_version", 0) > schema.SCHEMA_VERSION:
        r.fail("text in data/ is schema v%s, newer than this garden (v%d)" % (man["schema_version"], schema.SCHEMA_VERSION),
               "update garden (git pull)")
    elif man.get("schema_version", 0) < schema.SCHEMA_VERSION:
        r.warn("text in data/ is schema v%s; this garden writes v%d" % (man["schema_version"], schema.SCHEMA_VERSION),
               "garden data load, then garden data dump (and commit data/)")
    else:
        r.ok("text in data/ is schema v%d" % schema.SCHEMA_VERSION)
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for old in (os.path.join(repo, "seed_ingest"), os.path.join(repo, "scripts", "seed_ingest")):
        n = len(os.listdir(old)) if os.path.isdir(old) else 0
        if n:
            r.warn("%d file(s) in the old seed cache %s; your fetches now live in data/local/seed_ingest/" % (n, old),
                   "the next `seed_ingest.py fetch` moves them, or: mv %s/* %s/" % (old, os.path.join(root, "local", "seed_ingest")))
    tpl = os.path.join(root, "templates", "workbook.ods")
    (r.ok if os.path.exists(tpl) else r.warn)("workbook template %s" % ("present" if os.path.exists(tpl) else "missing"),
                                              None if os.path.exists(tpl) else "garden sheet template WORKBOOK.ods")
    p = db.db_path(root)
    if not os.path.exists(p):
        r.warn("no database at %s" % p, "garden data load (from the text) or garden data import-ods WORKBOOK.ods")
        return
    con = db.connect(root, readonly=True, check_version=False)
    v = db.user_version(con)
    if v != schema.SCHEMA_VERSION:
        r.fail("database schema v%d, this garden needs v%d" % (v, schema.SCHEMA_VERSION),
               "garden data migrate" if v < schema.SCHEMA_VERSION else "update garden (git pull)")
        return
    r.ok("database schema v%d" % v)
    stale = textio.stale_files(con, root)
    if stale:
        r.warn("text dump differs from the database in %d file(s): %s" % (len(stale), ", ".join(stale[:4])),
               "garden data dump (or garden data load to take the text's side)")
    else:
        r.ok("text dump matches the database")
    errs, warns = checks.run(con)
    if errs:
        r.fail("garden data check: %d error(s), %d warning(s)" % (len(errs), len(warns)), "garden data check")
    else:
        r.ok("garden data check: no errors, %d warning(s)" % len(warns))


LABELS = {"ok": "ok    ", "warn": "WARN  ", "fail": "FAIL  "}


def run(a, out):
    if a.fix_link:
        out.info("The garden command:")
        check_link(a, out, fix=True)
    findings = diagnose(a.data_dir, a.quick)
    for finding in findings:
        out.info(LABELS[finding.level] + finding.text + ("\n      -> " + finding.how_to_fix
                                                       if finding.how_to_fix and finding.level != "ok" else ""))
    failures = sum(1 for finding in findings if finding.level == "fail")
    warnings = sum(1 for finding in findings if finding.level == "warn")
    out.info("%d failure(s), %d warning(s)." % (failures, warnings))
    return PROBLEMS if failures else OK
