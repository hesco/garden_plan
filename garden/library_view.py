"""The documentation library in the desktop window (#489): docs/INDEX.md, docs/CONTRIBUTING.md and every page they
link to, as `garden docs` shows them in a terminal (@hesco, in chat, 2026-12-21 20:41: "can we use the md-viewer at
`garden docs` to display index and contribute in the app, without breaking navigation?"). Pages stay in the window;
links to websites open in the computer's browser."""
import html
import os
import re
import webbrowser

from . import paths
from .db import GardenError

ADDRESS_PREFIX = "/library/"
LIBRARY_FOLDERS = ("docs",)
WEB_LINK = re.compile(r"https?://[^\s)\"'<>]+")


def page_path(relative):
    """The library page's file for a path such as docs/INDEX.md, or GardenError: only Markdown in docs/ (or the
    README), never outside the code's folder."""
    root = os.path.realpath(paths.code_root())
    wanted = os.path.realpath(os.path.join(root, relative))
    inside = wanted.startswith(root + os.sep)
    allowed = relative == "README.md" or any(wanted.startswith(os.path.join(root, folder) + os.sep)
                                             for folder in LIBRARY_FOLDERS)
    if not (inside and allowed and wanted.endswith(".md") and os.path.isfile(wanted)):
        raise GardenError("no page %s in the library" % relative)
    return wanted


def read_page(relative):
    """(title, HTML of the page) for a library page: its first heading as the title."""
    with open(page_path(relative), encoding="utf-8") as page_file:
        text = page_file.read()

    heading = re.search(r"^#\s+(.+)$", text, flags=re.M)
    title = heading.group(1).strip() if heading else os.path.basename(relative)
    if heading:
        # the window's own heading shows the title; the page's would say it twice
        text = text[:heading.start()] + text[heading.end():]
    return title, with_window_links(to_html(text), relative)


def to_html(text):
    """Markdown as HTML, with markdown-it (which Textual, garden docs' viewer, is built on); without it, the page as
    plain text (rule 9)."""
    try:
        from markdown_it import MarkdownIt
    except ImportError:
        return ("<p class='note'>Install markdown-it-py (Debian: python3-markdown-it) to see this page formatted."
                "</p><pre>%s</pre>" % html.escape(text))
    return MarkdownIt("commonmark").enable("table").render(text)


def with_window_links(page_html, relative):
    """Links to other pages of the library stay in the window; links to websites open in the browser."""
    folder = os.path.dirname(relative)

    def relink(match):
        address = html.unescape(match.group(1))
        if address.startswith(("http://", "https://")):
            return "href='%s' data-outside='1'" % html.escape(address, quote=True)
        if address.startswith(("#", "mailto:")):
            return match.group(0)
        target, _, anchor = address.partition("#")
        resolved = os.path.normpath(os.path.join(folder, target)).replace(os.sep, "/")
        if os.path.isdir(os.path.join(paths.code_root(), resolved)):
            # a folder's link opens its index, as GitHub shows a folder's README
            resolved = resolved.rstrip("/") + "/README.md"
        if not resolved.endswith(".md"):
            return match.group(0)
        return "href='%s%s%s'" % (ADDRESS_PREFIX, html.escape(resolved, quote=True), "#" + anchor if anchor else "")

    return re.sub(r'href="([^"]*)"', relink, page_html)


def open_link(relative, address):
    """Open a website a library page links to, in the computer's browser: only an address the page itself holds."""
    with open(page_path(relative), encoding="utf-8") as page_file:
        held = set(WEB_LINK.findall(page_file.read()))
    if address not in held:
        raise GardenError("%s isn't a link on %s" % (address, relative))
    webbrowser.open(address)
    return address
