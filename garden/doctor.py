"""`garden doctor`: check this installation and the data. Each line is ok, WARN (something will not work, say
what) or FAIL (fix this first). Exit 0 when nothing failed, 4 when something did.

Python environment: garden runs from a virtualenv made with --system-site-packages, because LibreOffice's `uno`
module comes from the system Python (python3-uno) and cannot be pip-installed."""
import dataclasses, importlib, importlib.util, os, shutil, subprocess, sys
from . import schema, db, textio, check as checks
from .cli import OK, PROBLEMS, check_link

TARGET, NAME, HELP = "doctor", None, "check the installation and the data"
REPORT_MODULES = ["pypdf", "matplotlib", "playwright"]          # garden report build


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
    _docs_viewer(findings)
    _shell_function(findings)
    _places(findings, data_dir)
    _data(findings, data_dir)
    _usage_pages(findings, quick)
    _upgrade(findings, data_dir, quick)
    return findings


def _usage_pages(r, quick):
    """The Usage pages (#172): present and up to date with --help and their templates. A warning, never a failure:
    the pages are documentation, and `garden docs rebuild` writes them. --quick skips it (about a second)."""
    from . import docs, paths
    root = paths.code_root()
    if quick or not os.path.isdir(docs.templates_folder(root)):
        return

    result = docs.rebuild(root, check=True)
    missing = [page for page in result["stale"] if not os.path.exists(page)]
    if not result["stale"]:
        r.ok("Usage pages up to date (%d)" % len(result["unchanged"]))
    elif result["other_python"] and not missing:
        r.ok("Usage pages built with Python %s (this is %s; argparse's layout differs)"
             % (result["other_python"], docs.python_version()))
    else:
        r.warn("%d Usage page(s) missing or out of date with --help and their templates" % len(result["stale"]),
               "garden docs rebuild")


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
    if in_virtualenv():
        r.ok("running inside a virtualenv (%s)" % sys.prefix)
        ssp = venv_system_site_packages()
        if ssp is False:
            r.warn("the virtualenv cannot see system packages: Debian's python3-pypdf and python3-matplotlib, and the "
                   "optional python3-uno (for `sheet template`), are out of reach",
                   "recreate it: python3 -m venv --system-site-packages .venv && . .venv/bin/activate && pip install -e .")
        elif ssp:
            r.ok("virtualenv includes system site-packages (Debian's pypdf, matplotlib, python3-uno)")
    else:
        r.fail("not running inside a virtualenv (sys.prefix is %s)" % sys.prefix,
               "python3 -m venv --system-site-packages .venv && . .venv/bin/activate && pip install -e .")
    if in_virtualenv():
        from . import launcher
        for level, text, how in launcher.findings(launcher.survey()):
            (r.ok if level == "ok" else r.warn)("the garden command: " + text, how)
    _installed(r)
    from .version import describe
    git = shutil.which("git")
    if git:
        r.ok("version %s (git describe --tags)" % describe())
    else:
        r.warn("git not found: no version from tags, no `garden save`", "sudo apt install git")


def _installed(r):
    """The package in this environment, under its name (garden-plan) or the old one (garden): #220."""
    from . import version
    d = version.installed_distribution()
    if d is None:
        r.warn("garden is not installed in this environment (python3 -m garden still works)", "pip install -e .")
        return
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r.ok("%s %s installed in this environment" % (d.metadata["Name"], d.version))
    direct = d.read_text("direct_url.json") or ""
    if direct and "file://" in direct and here not in direct:
        r.warn("the installed garden points at another checkout: %s" % direct.strip(), "pip install -e . from this checkout")
    old = version.installed_distribution(version.OLD_DISTRIBUTION)
    if old is not None and version.installed_distribution(version.DISTRIBUTION) is not None:
        r.warn("an install under garden's old name (%s %s) is still in this environment, beside %s"
               % (version.OLD_DISTRIBUTION, old.version, version.DISTRIBUTION),
               "pip uninstall -y %s && pip install -e .   (the second step puts the garden command back)"
               % version.OLD_DISTRIBUTION)
    elif old is not None:
        r.warn("garden is installed under its old name, %s (renamed %s: #220)" % (version.OLD_DISTRIBUTION,
                                                                                 version.DISTRIBUTION),
               "pip uninstall -y %s && pip install -e ." % version.OLD_DISTRIBUTION)


def _libreoffice(r, quick):
    so = shutil.which("soffice")
    if not so:
        r.warn("LibreOffice (soffice) not found: optional, for opening the workbook; only `garden sheet template` "
               "needs it (`sheet build` and the report do not)",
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
        r.warn("python3-uno is not importable: only `garden sheet template` and `sheet build --writer uno` need it",
               hint)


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


def _shell_function(r):
    """`garden gardens open` per shell (#211): ok when the shell's startup file has shell-init; a WARN, with the fix,
    when it doesn't and there's more than one garden to open. Nothing to say for one garden."""
    from . import gardens
    if gardens.rc_has_line():
        r.ok("garden gardens open: set up in %s" % gardens.rc_file())
    elif len(gardens.all_gardens()) > 1:
        r.warn("garden gardens open isn't set up in %s: opening a garden per shell, and the prompt naming it, need it"
               % gardens.rc_file(), 'eval "$(%s gardens shell-init --install)"' % gardens.command_name())


def _docs_viewer(r):
    """Textual, for `garden docs` (#201): a WARN when it's missing or too old, never a FAIL (rule 9)."""
    from . import docs_read
    usable, why = docs_read.viewer_status()
    if usable:
        r.ok("docs viewer: %s (garden docs opens rendered pages)" % why)
    else:
        r.warn("docs viewer: %s; garden docs shows the pages as text in less" % why, docs_read.TEXTUAL_FIX)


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


def _upgrade(r, data_dir, quick):
    """A newer version waiting (#151 Q8): always reported, from the cached answer when it isn't time to check again;
    a full doctor checks when upgrade.check_frequency says it's due, --quick never reaches the network."""
    from . import config, upgrade
    try:
        _, settings = config.locate(data_dir)
    except Exception:
        settings = {}
    frequency = config.get(settings, "upgrade.check_frequency", upgrade.DEFAULT_FREQUENCY)
    channel = config.get(settings, "upgrade.channel", upgrade.DEFAULT_CHANNEL)

    waiting = upgrade.pending(frequency=frequency, channel=channel, may_check=not quick)
    checked = " (checked %s)" % waiting["checked_at"][:10] if waiting["checked_at"] else ""
    if waiting["latest"]:
        r.warn("garden %s is available; you run %s%s" % (waiting["latest"], waiting["current"], checked),
               "garden upgrade check (what changed), then garden upgrade backup")
    elif waiting["note"]:
        r.ok("upgrade check: %s" % waiting["note"])
    elif waiting["checked_at"]:
        r.ok("garden %s is the latest%s" % (waiting["current"], checked))
    elif frequency in ("manually", "never"):
        r.ok("upgrades: checked only when you run garden upgrade check (upgrade.check_frequency = %s)" % frequency)
    else:
        r.ok("upgrades: not checked yet (garden upgrade check)")

    folder = upgrade.backup_dir(config.get(settings, "upgrade.backup_dir", upgrade.DEFAULT_BACKUP_DIR))
    sets, size = upgrade.disk_use(folder)
    if sets:
        r.ok("%d garden backup(s) using %.1f MB of disk in %s (garden upgrade backups --purge clears old ones)"
             % (sets, size / 1e6, folder))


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
                   "move them: mv -n %s/* %s/" % (old, os.path.join(root, "local", "seed_ingest")))
    tpl = os.path.join(root, "templates", "workbook.ods")
    (r.ok if os.path.exists(tpl) else r.warn)("workbook template %s" % ("present" if os.path.exists(tpl) else "missing"),
                                              None if os.path.exists(tpl) else "garden sheet template WORKBOOK.ods")
    p = db.db_path(root)
    if not os.path.exists(p):
        r.warn("no database at %s" % p, "garden data load (from the text) or garden data import-ods WORKBOOK.ods")
        return
    connection = db.connect(root, readonly=True, check_version=False)
    try:
        check_database(r, connection, root)
    finally:
        connection.close()


def check_database(r, con, root):
    """Schema version, text dump and `garden data check`. The caller closes the connection, so a long-running
    caller (garden serve's health page) does not leak one per visit."""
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
