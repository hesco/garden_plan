"""Running the legacy report's stages (scripts/build_report.py), each a separate Python process.

LibreOffice's Python bridge can crash a script with SIGSEGV as the interpreter exits, after the script has saved its
work. On Python 3.13 with LibreOffice 25.2 it does so every time (#108). So:

- a stage that crashed after writing a complete output (written during this attempt; an .ods that opens as a whole
  zip with its content.xml) is accepted, and says so;
- any other SIGSEGV runs the stage again (stages are idempotent), up to `tries` times;
- any other failure stops the build.
"""
import os
import signal
import subprocess
import sys
import time
import zipfile


def run_stage(arguments, output=None, tries=3, python=sys.executable, say=print):
    for attempt in range(1, tries + 1):
        started = time.time()
        result = subprocess.run([python, *arguments])
        if result.returncode == 0:
            return

        crashed = result.returncode == -signal.SIGSEGV
        name = os.path.basename(arguments[0])
        if crashed and wrote_complete_output(output, started):
            say("   %s crashed as it exited (SIGSEGV, LibreOffice bridge, #108) after writing %s: its output is kept"
                % (name, os.path.basename(output.rstrip("/"))))
            return
        if not crashed or attempt == tries:
            raise subprocess.CalledProcessError(result.returncode, [python, *arguments])
        say("   %s crashed (SIGSEGV, a known LibreOffice-bridge fault); running it again (%d/%d)"
            % (name, attempt + 1, tries))


def wrote_complete_output(output, started):
    """True when the stage's output was written during this attempt and, for a workbook, opens as a whole .ods."""
    if not output or not os.path.exists(output) or os.path.getmtime(output) < started - 1:
        return False
    if not output.endswith(".ods"):
        return True
    try:
        with zipfile.ZipFile(output) as workbook:
            return workbook.testzip() is None and "content.xml" in workbook.namelist()
    except zipfile.BadZipFile:
        return False
