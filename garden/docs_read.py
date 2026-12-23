"""`garden docs [index|app|ag_science|dev|claude|PAGE] [--list]`: read garden's documentation in the terminal (#193).

    garden docs                  # docs/INDEX.md, the library's front door (garden docs index, the same)
    garden docs read recovery    # one page, by name or path (#288): dev/recovery, docs/dev/recovery.md, Recovery
    garden docs recovery         # the same: a word that isn't a part of the library is a page's name
    garden docs app              # using garden: install, getting started, the commands
    garden docs ag_science       # the growing science garden's projections rest on
    garden docs dev              # developing garden: contributing, principles, architecture
    garden docs claude           # the notes Claude works from
    garden docs --list           # every page, as plain text (for scripts, or a terminal without a viewer)

Pages open in Textual's Markdown viewer, one of garden's dependencies (#201): rendered headings, tables and
code, links you can follow and come back from, and a table of contents. Without it, garden says how to install it
and opens the page in `less` (or $PAGER); without a terminal, it prints the page.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

from . import paths
from .cli import OK, ERROR

FORMATTER = argparse.RawDescriptionHelpFormatter        # the examples above keep their lines
TARGET, NAME, HELP = "docs", "read", "read the documentation (garden docs, garden docs app|ag_science|dev|claude, or a page)"
ALIASES = ["index", "app", "ag_science", "dev", "claude"]   # `garden docs app` opens that part of the library
DEFAULT = True                                           # `garden docs` alone opens the index
SECTIONS = ("app", "ag_science", "dev", "claude")        # the parts; `index` (and read) open the whole index

INDEX = os.path.join("docs", "INDEX.md")
SECTION_INDEXES = {"app": os.path.join("docs", "app", "README.md"),
                   "ag_science": os.path.join("docs", "ag_science", "README.md"),
                   "dev": os.path.join("docs", "dev", "README.md"),
                   "claude": os.path.join(".claude", "index.md")}
LIBRARY_FOLDERS = ("docs", ".claude")                  # where the library's pages live, besides README.md
NOT_PAGES = (os.path.join("docs", "dev", "issues"), os.path.join("docs", "app", "templates"))
LINK = re.compile(r"\[([^\]]+)\]\(([^)#\s]+\.md)(#[^)]*)?\)")


TAKES_A_PAGE = True                                      # `garden docs PAGE` is `garden docs read PAGE` (#288)


def add_arguments(p):
    p.add_argument("--list", action="store_true", help="print every page of the library (title and path), not a viewer")
    if p.prog.split()[-1] == NAME:
        p.add_argument("page", nargs="?", metavar="PAGE",
                       help="a page by name or path: getting_started, app/getting_started, docs/dev/recovery.md")


# ------------------------------------------------------------------ which page
def code_root():
    return paths.code_root()


def page_for(section, root=None):
    """(path, heading to open at or None) for a part of the library: each part's own index (docs/app/README.md,
    docs/ag_science/README.md, docs/dev/README.md, .claude/index.md: #175, #184), or docs/INDEX.md for the whole."""
    root = root or code_root()
    if section in SECTION_INDEXES:
        return os.path.join(root, SECTION_INDEXES[section]), None
    return os.path.join(root, INDEX), None


def library(root=None):
    """[(section heading, title, path relative to the code)] for every page docs/INDEX.md links, in its order."""
    root = root or code_root()
    index = os.path.join(root, INDEX)
    pages = []
    heading = ""
    with open(index, encoding="utf-8") as index_file:
        for line in index_file:
            if line.startswith("## "):
                heading = line[3:].strip()
            for title, target, _ in LINK.findall(line):
                path = os.path.normpath(os.path.join(os.path.dirname(INDEX), target))
                if path not in [listed for _, _, listed in pages]:       # each page once, at its first link
                    pages.append((heading, title, path))
    return pages


def unreachable_and_broken(root=None):
    """(pages nothing reaches from docs/INDEX.md, links whose target is missing): a library whose every page is
    found, and every link goes somewhere. Generated per-command pages count as reached through docs/app/Usage.md."""
    root = root or code_root()
    seen, broken = set(), []
    waiting = [INDEX]
    while waiting:
        page = waiting.pop()
        if page in seen:
            continue
        seen.add(page)
        with open(os.path.join(root, page), encoding="utf-8") as page_file:
            text = page_file.read()
        for _, target, _ in LINK.findall(text):
            if re.match(r"^[a-z]+://", target):
                continue
            linked = os.path.normpath(os.path.join(os.path.dirname(page), target))
            if not os.path.exists(os.path.join(root, linked)):
                broken.append("%s -> %s" % (page, target))
            elif linked not in seen:
                waiting.append(linked)
    wanted = [path for path in markdown_pages(root) if path not in seen]
    return wanted, broken


def markdown_pages(root):
    """The library's pages: README.md and the Markdown under docs/ and .claude/ (not docs/dev/issues/'s design
    records, which the development history links as a folder, nor the Usage templates)."""
    pages = [name for name in os.listdir(root) if name.endswith(".md")]
    for folder in LIBRARY_FOLDERS:
        for here, folders, files in os.walk(os.path.join(root, folder)):
            relative = os.path.relpath(here, root)
            folders[:] = [name for name in folders if os.path.join(relative, name) not in NOT_PAGES]
            pages += [os.path.join(relative, name) for name in files if name.endswith(".md")]
    return sorted(pages)


def page_key(text):
    """A name as the finder compares it: any case, without .md or a leading docs/, a hyphen or a space for _."""
    key = text.strip().lower().replace("\\", "/")
    key = re.sub(r"\.md$", "", key)
    key = re.sub(r"^\./", "", key)
    key = re.sub(r"^docs/", "", key)
    return re.sub(r"[-\s]+", "_", key)


def resolve_page(name, root=None):
    """(path, matches) for a page asked for by name or path (#288): path is the one page that matches, or None;
    matches are the pages' paths (relative to the code) when more than one does, or the closest names when none does.
    Importable, for the window and the API."""
    import difflib

    root = root or code_root()
    wanted = page_key(name)
    pages = markdown_pages(root)
    by_path = {page_key(page): page for page in pages}

    if wanted in by_path:
        return os.path.join(root, by_path[wanted]), []

    by_name = [page for page in pages if page_key(os.path.basename(page)) == wanted.split("/")[-1]]
    ending_so = [page for page in by_name if page_key(page).endswith(wanted)]
    if len(ending_so) == 1:
        return os.path.join(root, ending_so[0]), []
    if ending_so:
        return None, ending_so

    names = sorted({page_key(os.path.basename(page)) for page in pages})
    closest = difflib.get_close_matches(wanted.split("/")[-1], names, n=5, cutoff=0.5)
    return None, [page for page in pages if page_key(os.path.basename(page)) in closest]


# ------------------------------------------------------------------ showing it
TEXTUAL_FIX = "pip install -e . again from your garden checkout (or: pip install textual)"


def viewer_status():
    """Whether Textual's Markdown viewer can show the pages: (True, 'Textual 2.1.2') or (False, why not).
    Textual is one of garden's dependencies (#201), so `pip install -e .` brings it; this is for an install made
    without it, or with a Textual too old to have MarkdownViewer (Debian 12 packages 0.1.13): those fall back to
    less instead of failing (rule 9)."""
    try:
        import textual
    except ImportError:
        return False, "Textual is not installed"
    version = getattr(textual, "__version__", None) or package_version("textual") or "of unknown version"
    try:
        from textual.widgets import MarkdownViewer  # noqa: F401
    except ImportError:
        return False, "Textual %s is too old to have its Markdown viewer" % version
    return True, "Textual %s" % version


def package_version(name):
    """An installed package's version from its metadata, or None."""
    try:
        from importlib.metadata import version, PackageNotFoundError
    except ImportError:                                   # Python 3.7 and older
        return None
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def textual_available():
    return viewer_status()[0]


WEB_ADDRESS = re.compile(r"^(https?|mailto):", re.IGNORECASE)


def is_web_address(href):
    """A link that belongs in the web browser (https://, mailto:), not a page of the library (#204)."""
    return bool(WEB_ADDRESS.match(href))


def library_app(path):
    """The Textual app that shows the library from path: MarkdownViewer, its table of contents, q to quit.

    Textual's Markdown widget opens every clicked link in the web browser unless it's made with open_links=False,
    and MarkdownViewer also follows the link itself: a click opened the page in both, and the browser showed a 404
    for a relative path (#204). So the viewer is made with open_links=False and follows the library's links alone;
    a web address still goes to the browser."""
    from textual.app import App
    from textual.widgets import Markdown, MarkdownViewer

    class LibraryViewer(MarkdownViewer):
        def _on_markdown_link_clicked(self, message: Markdown.LinkClicked):
            if is_web_address(message.href):        # Textual also runs MarkdownViewer's own handler unless...
                message.prevent_default()           # ...the default is prevented: it would try to load the URL
                message.stop()
                self.app.open_url(message.href)

    def viewer():
        try:
            return LibraryViewer(show_table_of_contents=True, open_links=False)
        except TypeError:                            # a Textual from before open_links
            return LibraryViewer(show_table_of_contents=True)

    class Library(App):
        BINDINGS = [("q", "quit", "Quit")]

        def compose(self):
            yield viewer()

        async def on_mount(self):
            await self.query_one(MarkdownViewer).go(path)

    return Library()


def show_in_textual(path):
    """Textual's MarkdownViewer: rendered, links followed (and back), a table of contents. q quits."""
    library_app(path).run()


def section_text(text, heading):
    """The page from its `heading` line to the next heading of that level; the whole page without a heading."""
    if not heading or heading not in text.splitlines():
        return text
    lines = text.splitlines(keepends=True)
    start = [line.rstrip("\n") for line in lines].index(heading)
    level = heading.split(" ")[0] + " "
    end = next((number for number in range(start + 1, len(lines)) if lines[number].startswith(level)), len(lines))
    return "".join(lines[start:end])


def show_in_pager(path, heading):
    """less (or $PAGER), opened at the section's heading when there is one."""
    pager = os.environ.get("PAGER") or ("less" if shutil.which("less") else None)
    if not pager:
        return False
    command = pager.split()
    if heading and os.path.basename(command[0]) == "less":
        command += ["+/^" + re.escape(heading)]
    return subprocess.call(command + [path]) == 0


def say_no_single_page(page, matches, root, out):
    """More than one page matches (list them; open none), or none does (say so, and the closest names)."""
    wanted = page_key(page)
    exact = [match for match in matches if page_key(os.path.basename(match)) == wanted.split("/")[-1]]
    if exact:
        out.err("garden docs: %d pages are called %s; say which, by its path:" % (len(exact), page))
    elif matches:
        out.err("garden docs: no page is called %s. The closest:" % page)
    else:
        out.err("garden docs: no page is called %s. garden docs --list shows every page." % page)
    for match in matches:
        out.err("  garden docs read %s" % re.sub(r"^docs/", "", match)[:-len(".md")])
    return ERROR


def run(a, out):
    root = code_root()
    if not os.path.exists(os.path.join(root, INDEX)):
        out.err("garden docs: no documentation beside this garden (%s). On GitHub: "
                "https://github.com/hesco/garden_plan/blob/master/docs/INDEX.md" % os.path.join(root, INDEX))
        return ERROR

    if a.list:
        heading = None
        for section, title, path in library(root):
            if section != heading:
                out.info(("\n" if heading else "") + section)
                heading = section
            out.info("  %-58s %s" % (title, path))
        return OK

    page = getattr(a, "page", None)
    if page:
        path, matches = resolve_page(page, root)
        if path is None:
            return say_no_single_page(page, matches, root, out)
        heading = None
    else:
        section = a.sub if a.sub in SECTIONS else None
        path, heading = page_for(section, root)
    if not sys.stdout.isatty():
        with open(path, encoding="utf-8") as page:
            sys.stdout.write(section_text(page.read(), heading))
        return OK
    usable, why = viewer_status()
    if usable:
        try:
            show_in_textual(path)
            return OK
        except Exception as problem:                     # a viewer problem never keeps you from the page (rule 9)
            out.err("WARN  the Markdown viewer failed (%s); showing the page as text" % problem)
    else:
        out.info("WARN  %s, so the page is shown as text. For rendered pages with links you can follow: %s"
                 % (why, TEXTUAL_FIX))                   # a warning (orange), not an error: the page still opens
    if not show_in_pager(path, heading):
        with open(path, encoding="utf-8") as page:
            sys.stdout.write(page.read())
    return OK
