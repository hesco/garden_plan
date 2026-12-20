"""Put garden's documentation into the phone app (#391): every .md in docs/ as a page of HTML, read with no network.

    python3 phone/tools/build_docs.py                 # into phone/src/garden_phone/resources/docs/
    python3 phone/tools/build_docs.py --out FOLDER    # somewhere else (the tests)
"""
import argparse
import html
import os
import re
import sys

import markdown

CODE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(CODE, "docs")
OUT = os.path.join(CODE, "phone", "src", "garden_phone", "resources", "docs")
PHONE_INDEX = os.path.join("app", "phone", "INDEX.md")
EVERYTHING_ELSE_MARKER = "<!-- The build lists every other page in docs/ here"
REPOSITORY = "https://github.com/hesco/garden_plan/blob/master/"

# Pages kept out of the app: the history's records and the templates the Usage pages are made from.
LEFT_OUT = ("dev/issues/", "app/templates/", "dev/data_changes/")

SECTIONS = (
    ("app/", "Using garden"),
    ("ag_science/", "Growing science"),
    ("dev/", "Developing garden"),
    ("", "Elsewhere in the library"),
)

MARKDOWN_LINK = re.compile(r"\]\(([^)\s]+)\)")

STYLE = """
body { font-family: sans-serif; font-size: 16px; line-height: 1.5; margin: 12px; color: #1a1a1a;
       overflow-wrap: break-word; word-wrap: break-word; }
h1 { font-size: 1.5em; } h2 { font-size: 1.25em; margin-top: 1.4em; } h3 { font-size: 1.1em; }
a { color: #0072B2; }
code { font-size: 0.9em; background: #f2f2f2; padding: 0 3px; }
pre { background: #f2f2f2; padding: 8px; overflow-x: auto; white-space: pre; }
pre code { background: none; padding: 0; }
table { border-collapse: collapse; display: block; overflow-x: auto; }
th, td { border: 1px solid #ccc; padding: 4px 6px; vertical-align: top; }
img { max-width: 100%; }
"""


def build(docs=DOCS, out=OUT):
    """Write every page, then the phone's index. Returns the number of pages written."""
    pages = all_pages(docs)

    for relative in pages:
        source = read(os.path.join(docs, relative))
        if relative == PHONE_INDEX:
            source = with_everything_else(source, pages, relative, docs)
        write_page(out, relative, source, pages)

    return len(pages)


def all_pages(docs):
    """Every .md under docs, as paths relative to it, but those LEFT_OUT."""
    pages = []
    for folder, subfolders, files in os.walk(docs):
        subfolders.sort()
        for name in sorted(files):
            if not name.endswith(".md"):
                continue
            relative = os.path.relpath(os.path.join(folder, name), docs).replace(os.sep, "/")
            if not relative.startswith(LEFT_OUT):
                pages.append(relative)
    return pages


def with_everything_else(index_source, pages, index_path, docs=DOCS):
    """The phone's index with every page it doesn't already link to listed under the marker, by section. Without the
    marker, the index is left as written (culled)."""
    if EVERYTHING_ELSE_MARKER not in index_source:
        return index_source

    linked = {resolve(index_path, target) for target in MARKDOWN_LINK.findall(index_source)}
    listed = []
    for prefix, title in SECTIONS:
        in_section = [page for page in pages
                      if page not in linked and page != index_path and section_of(page) == prefix]
        if not in_section:
            continue
        listed.append("\n### %s\n" % title)
        for page in in_section:
            listed.append("- [%s](%s)" % (page_title(docs, page), os.path.relpath(page, os.path.dirname(index_path))))

    return index_source + "\n" + "\n".join(listed) + "\n"


def section_of(page):
    for prefix, title in SECTIONS:
        if prefix and page.startswith(prefix):
            return prefix
    return ""


def page_title(docs, page):
    """A page's first heading, else its file name."""
    for line in read(os.path.join(docs, page)).splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return page


def write_page(out, relative, source, pages):
    """One page as HTML, its links to other pages pointing at their HTML, and links out of docs/ to GitHub."""
    source = MARKDOWN_LINK.sub(lambda match: "](%s)" % phone_link(relative, match.group(1), pages), source)
    body = markdown.markdown(source, extensions=["tables", "fenced_code", "toc"])
    title = page_title_from(source) or relative

    target = os.path.join(out, relative[:-len(".md")] + ".html")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as page:
        page.write("<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\">"
                   "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
                   "<title>%s</title><style>%s</style></head><body>\n%s\n</body></html>\n"
                   % (html.escape(title), STYLE, body))


def page_title_from(source):
    heading = re.search(r"^# (.+)$", source, re.M)
    return heading.group(1).strip() if heading else ""


def phone_link(from_page, target, pages):
    """Where a link goes in the app: another page's HTML; a page outside docs/ (or left out) on GitHub; the web as
    it is."""
    if re.match(r"^[a-z]+:", target) or target.startswith("#"):
        return target

    path, _, anchor = target.partition("#")
    resolved = resolve(from_page, path)
    if resolved in pages:
        html_path = os.path.relpath(resolved[:-len(".md")] + ".html", os.path.dirname(from_page) or ".")
        return html_path + ("#" + anchor if anchor else "")

    on_github = os.path.normpath(os.path.join("docs", os.path.dirname(from_page), path)).replace(os.sep, "/")
    return REPOSITORY + on_github + ("#" + anchor if anchor else "")


def resolve(from_page, target):
    """A link's target relative to docs/ ("../install.md" from app/phone/INDEX.md is app/install.md)."""
    path = target.partition("#")[0]
    return os.path.normpath(os.path.join(os.path.dirname(from_page), path)).replace(os.sep, "/")


def read(path):
    with open(path, encoding="utf-8") as source:
        return source.read()


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--docs", default=DOCS, help="the docs folder to read (default: this checkout's)")
    parser.add_argument("--out", default=OUT, help="the folder to write the pages to (default: the app's resources)")
    options = parser.parse_args(arguments)
    count = build(docs=options.docs, out=options.out)
    print("%d pages of documentation in %s" % (count, options.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())

# build_docs.py: garden's docs/ as HTML pages inside the phone app (#391).
#
# The phone's index
#   docs/app/phone/INDEX.md, written for phone users: their pages first. Under its marker line the build lists every
#   page it doesn't link to already, by section; deleting the marker culls that list, and the pages stay in the app
#   for links to reach.
# Links
#   A link to another page in docs/ points at that page's HTML in the app. A link outside docs/ (the README, the
#   code) or to a page left out goes to the file on GitHub, which needs the network. Web links stay as they are.
# When it runs
#   In the Android build (.github/workflows/phone_android.yml), before Briefcase packs the app, so a page added to
#   docs/ is in the next build with no other change. The pages are not committed (.gitignore).
# Needs
#   Python's markdown package (pip install markdown; Debian: python3-markdown).
