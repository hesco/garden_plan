"""The report and the calendar from the window (#356, #366): make the PDF, open it in the computer's PDF viewer, or
read it in the window itself; make the calendar file and open it in the calendar app, which needs no Chromium (rule 9: when the PDF can't be made, the report can still be read and printed)."""
import glob
import os
import subprocess
import sys

from . import db
from .db import GardenError


def report_folder(data_folder):
    return os.path.join(data_folder, "local", "out", "report")


def make_pdf(data_folder):
    """Build the PDF, as `garden report build`. Returns {"pdf", "pages", "sections", "warnings"}.

    Workbook edits not yet pulled are a warning here, not a stop: the window reports the database it shows."""
    from . import report, report_build

    workbook, edits = report_build.unpulled_edits(data_folder)
    warnings = []
    if edits:
        warnings.append("%s has %d edit(s) not in the database; the report shows the database. "
                        "`garden sheet pull` brings them in." % (workbook, len(edits)))

    result = report.build(data_folder, report_folder(data_folder),
                          photo_folder=report.default_photo_folder(data_folder))

    return {
        "pdf": result["pdf"],
        "pages": result["pages"],
        "sections": [{"title": title, "first_page": first_page, "pages": pages}
                     for title, first_page, pages in result["sections"]],
        "warnings": warnings,
    }


def latest_pdf(data_folder):
    """The newest report PDF made for this garden, or None."""
    made = glob.glob(os.path.join(report_folder(data_folder), "*.pdf"))

    if not made:
        return None

    return max(made, key=os.path.getmtime)


def pdf_freshness(data_folder):
    """{"pdf", "made", "stale"} for the newest report PDF: when it was made, and whether the plan has changed since
    (@hesco, in chat, 2026-12-21 14:35: "The 'Open the pdf' button opens a 17 page report built on an empty plan").
    None when no PDF has been made."""
    import datetime

    pdf = latest_pdf(data_folder)
    if not pdf:
        return None

    made = os.path.getmtime(pdf)
    plan_changed = os.path.getmtime(db.db_path(data_folder)) if os.path.isfile(db.db_path(data_folder)) else 0
    return {"pdf": pdf, "made": datetime.datetime.fromtimestamp(made).isoformat(timespec="minutes"),
            "stale": plan_changed > made}


def email_file(path, subject, platform=None, run=None):
    """Open a new message in the computer's mail program with path attached, for the gardener to address and send
    (#487: "Email it", the first way to a phone). Linux: xdg-email; Windows: Outlook; macOS: Mail. Raises GardenError,
    naming the file to attach from webmail, when there's no mail program to ask (Q2's lean)."""
    import shutil

    platform = platform or sys.platform
    run = run or (lambda command: subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                   env=desktop_environment()))
    if not path or not os.path.isfile(path):
        raise GardenError("there is no calendar to send yet: make it first")

    if platform.startswith("win"):
        outlook = ("$mail = (New-Object -ComObject Outlook.Application).CreateItem(0); "
                   "$mail.Subject = '%s'; [void]$mail.Attachments.Add('%s'); $mail.Display()"
                   % (subject.replace("'", "''"), path.replace("'", "''")))
        command = ["powershell", "-NoProfile", "-Command", outlook]
    elif platform == "darwin":
        script = ('tell application "Mail" to make new outgoing message with properties {subject:"%s", visible:true}'
                  ' \n tell result to make new attachment with properties {file name:(POSIX file "%s")} at after the'
                  ' last paragraph' % (subject.replace('"', ""), path.replace('"', "")))
        command = ["osascript", "-e", script]
    else:
        command = linux_mail_command(path, subject)

    if command is None or not shutil.which(command[0]):
        raise GardenError(no_mail_program(path))
    try:
        run(command)
    except OSError:
        raise GardenError(no_mail_program(path))
    return path


# Mail programs that drop the attachment xdg-email hands them in a mailto address, and take it on their own
# command line instead (@hesco, in chat, 2026-12-21 21:00: Sylpheed "fails to attach the ical file")
ATTACHING_THEMSELVES = ("sylpheed", "claws-mail")


def linux_mail_command(path, subject, default_handler=None):
    """The command that opens a new message with path attached: the mail program's own --attach when it is one
    that ignores xdg-email's, otherwise xdg-email. None when there's neither."""
    import shutil
    import urllib.parse

    handler = default_handler if default_handler is not None else mailto_handler()
    for program in ATTACHING_THEMSELVES:
        if program in handler.lower() and shutil.which(program):
            return [program, "--compose", "mailto:?subject=" + urllib.parse.quote(subject), "--attach", path]

    if shutil.which("xdg-email"):
        return ["xdg-email", "--subject", subject, "--attach", path]
    return None


def mailto_handler():
    """The desktop file that opens mailto: addresses here (xdg-mime), such as sylpheed.desktop; "" if unknown."""
    try:
        asked = subprocess.run(["xdg-mime", "query", "default", "x-scheme-handler/mailto"],
                               capture_output=True, text=True, timeout=10, env=desktop_environment())
    except (OSError, subprocess.SubprocessError):
        return ""
    return asked.stdout.strip()


def no_mail_program(path):
    return ("there's no mail program here to open: attach %s from your webmail, or use Show the folder" % path)


def open_in_viewer(path, what="report", mime_type=None):
    """Open a file in the computer's own app for it (a PDF viewer, a calendar), or a folder in its file manager.
    Raises GardenError when there is nothing to open yet, no app to open it with, or the opener gave up: a click
    is answered, never left to fail in silence (rule 10; @hesco, in chat, 2027-01-01 17:42)."""
    if not path or not os.path.exists(path):
        raise GardenError("there is no %s to open yet: make it first" % what)

    if sys.platform.startswith("win"):
        os.startfile(path)
        return path

    if mime_type and sys.platform.startswith("linux") and installed_default_app(mime_type) is False:
        raise GardenError(no_app_to_open(path, what, mime_type))

    opener = "open" if sys.platform == "darwin" else "xdg-open"
    try:
        process = subprocess.Popen([opener, path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   env=desktop_environment())
    except OSError as error:
        raise GardenError("couldn't open %s (%s); it's saved there, to open as you like" % (path, error)) from error

    if opener_gave_up(process):
        raise GardenError(no_app_to_open(path, what, mime_type))
    return path


# How long to wait for the opener to say it couldn't; an opener still running after this has started an app
OPENER_GRACE_SECONDS = 2


def opener_gave_up(process):
    """True when xdg-open (or open) exited with an error within a moment: it found no app, or the app it found
    wouldn't start. One still running has handed the file to an app."""
    try:
        status = process.wait(timeout=OPENER_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        return False

    return status != 0


def installed_default_app(mime_type):
    """Whether this desktop has an app installed to open mime_type: True or False, or None when xdg-mime can't
    say. A default can name an app that isn't installed (korganizer-view.desktop without KOrganizer), so the
    desktop file itself is looked for."""
    try:
        asked = subprocess.run(["xdg-mime", "query", "default", mime_type],
                               capture_output=True, text=True, timeout=10, env=desktop_environment())
    except (OSError, subprocess.SubprocessError):
        return None

    desktop_file = asked.stdout.strip()
    if not desktop_file:
        return False

    return any(os.path.isfile(candidate) for candidate in desktop_file_paths(desktop_file))


def desktop_file_paths(desktop_file):
    """Where a desktop file can be: applications/ under $XDG_DATA_HOME and each of $XDG_DATA_DIRS, also in a
    subfolder where its name has a dash (kde4-kate.desktop is kde4/kate.desktop)."""
    environment = desktop_environment()
    data_home = environment.get("XDG_DATA_HOME") or os.path.join(environment.get("HOME", "~"), ".local", "share")
    data_dirs = (environment.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")

    names = [desktop_file]
    if "-" in desktop_file:
        names.append(desktop_file.replace("-", "/", 1))

    return [os.path.join(folder, "applications", name) for folder in [data_home] + data_dirs for name in names]


def desktop_environment():
    """The environment to ask the desktop in: its default apps and mail program. In a garden dev try, the
    gardener's real home, where those are set, so a try opens what the installed app would (@hesco, in chat,
    2027-01-01 18:56); the try's garden stays in the try. Elsewhere, this process's own."""
    environment = dict(os.environ)
    real_home = environment.get("GARDEN_TRY_REAL_HOME")
    if not real_home or not os.path.isdir(real_home):
        return environment

    environment.update(HOME=real_home,
                       XDG_CONFIG_HOME=os.path.join(real_home, ".config"),
                       XDG_DATA_HOME=os.path.join(real_home, ".local", "share"),
                       XDG_CACHE_HOME=os.path.join(real_home, ".cache"))
    return environment


def no_app_to_open(path, what, mime_type=None):
    """What to do when nothing here opens the file: the ways that need no app, and how to choose one."""
    said = "no app here opens the %s: it's saved at %s, to open as you like." % (what, path)
    if what == "calendar":
        said = ("no calendar app here opens it: it's saved at %s. Show the folder to import it from your calendar's "
                "own menu, or Email it." % path)

    if mime_type:
        said += (" To choose an app: your desktop's file associations for %s, or xdg-mime default APP.desktop %s."
                 % (mime_type, mime_type))
    return said


def read_here_html(data_folder):
    """The report's pages as one HTML document, for reading and printing in the window. No Chromium needed: the
    charts are SVG. The variety pages and the workbook's texts stay in the PDF."""
    from .report import content, render

    connection = db.connect(data_folder, readonly=True)
    try:
        report = content.report_content(connection, data_folder)
    finally:
        connection.close()

    body = "".join([
        WINDOW_BAR,
        "<div class='read-here'>",
        render.cover_html(report),
        render.budget_html(report),
        render.shopping_html(report),
        render.settings_html(report),
        render.plantings_html(report),
        render.weekly_html(report),
        "</div>",
    ])
    return render.html_document(body)


# A bar along the top of the report read in the window: back to the garden, and print. Hidden when printed.
WINDOW_BAR = ("<style>.window-bar { position: sticky; top: 0; background: #f3f6f1; padding: 8px 12px; "
              "border-bottom: 1px solid #c5cec5; font: 14px sans-serif; z-index: 5; } "
              ".window-bar a, .window-bar button { margin-right: 14px; } "
              "@media print { .window-bar { display: none; } } "
              "@media screen { body { background: #eef1ec; margin: 0; } "
              ".read-here { max-width: 8.5in; margin: 1.2rem auto; padding: 0.6in 0.7in; background: #ffffff; "
              "box-shadow: 0 1px 8px rgba(0,0,0,.12); box-sizing: border-box; } }</style>"
              "<div class='window-bar'><a href='/report'>Back to the garden</a>"
              "<button onclick='window.print()'>Print</button></div>"
              # Ctrl-P (#482) comes here with ?print=1: the system's print dialog, to a printer or a PDF anywhere
              "<script>if (new URLSearchParams(location.search).get('print') === '1') "
              "window.addEventListener('load', function () { setTimeout(function () { window.print(); }, 300); });"
              "</script>")
