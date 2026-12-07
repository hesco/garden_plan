"""`garden sheet open`: open the workbook in LibreOffice."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'sheet', 'open', 'open the workbook in LibreOffice'
DEFAULTS = {'output': None}


def add_arguments(p):
    p.add_argument("file", metavar="FILE", nargs="?")


def run(a, out):
    import shutil, subprocess
    root = db.data_dir(a.data_dir)
    src = sheet_path(a, root)
    if not os.path.exists(src):
        raise GardenError("No workbook at %s. Run `garden sheet build`." % src)
    exe = shutil.which("soffice") or shutil.which("xdg-open")
    if not exe:
        raise GardenError("Neither soffice nor xdg-open found.")
    subprocess.Popen([exe, src], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    out.info("Opening %s (enable macros for pair auto-balance)." % src)
    return OK
