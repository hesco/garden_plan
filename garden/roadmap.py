"""The roadmap (#81) kept current (#235): closed tickets and pull requests struck through, finished audits archived.

@hesco, 2026-12-12: "Can we set up the roadmap so its updated by overstriking tickets and pull requests as they are
closed. Then when an audit's responses have been completed, I want to archive that work on an audit ticket where that
work does not get lost, but we get to declutter the pinned #81."

The text work is plain functions (strike_closed, find_section, archive_section) that take and return text, so they
are tested offline; the GitHub calls are kept apart (closed_numbers, issue_body, ...), through garden/github.py.
"""
import datetime
import re

from . import github
from .db import GardenError

ROADMAP = 81
LABEL = "roadmap"

# Code, which is never changed: fenced blocks first, then inline spans (`#12`, ``#12``), then a link's address.
CODE_OR_ADDRESS = re.compile(r"```.*?```|(`+).*?\1|\]\([^)]*\)|https?://\S+", re.S)

# A reference: #N, not inside a word or an address (a/b#12, &#12;), not a heading's #, not struck already (~~#12~~).
REFERENCE = re.compile(r"(?<![\w/&#~])#(\d+)\b(?!~~)")


# ---------------------------------------------------------------------------------------------- striking through
def references(body):
    """The numbers the body mentions as #N, outside code and addresses."""
    found = set()
    for text, is_code in _pieces(body):
        if not is_code:
            found.update(int(number) for number in REFERENCE.findall(text))
    return found


def strike_closed(body, closed):
    """The body with every #N in `closed` struck through (~~#N~~), and the numbers struck. Code, link addresses and
    what's struck already are left alone, so running it again changes nothing."""
    struck = []

    def strike(match):
        number = int(match.group(1))
        if number not in closed:
            return match.group(0)
        struck.append(number)
        return "~~#%d~~" % number

    pieces = [text if is_code else REFERENCE.sub(strike, text) for text, is_code in _pieces(body)]
    return "".join(pieces), sorted(set(struck))


def _pieces(body):
    """[(text, is_code)]: the body cut into code (and addresses) and the rest, in order."""
    pieces = []
    position = 0
    for match in CODE_OR_ADDRESS.finditer(body):
        pieces.append((body[position:match.start()], False))
        pieces.append((match.group(0), True))
        position = match.end()
    pieces.append((body[position:], False))
    return pieces


# ---------------------------------------------------------------------------------------------- archiving a section
def _heading(line):
    """(level, text) when the line is a heading: a markdown heading (# to ######, level 1-6), or a line that is all
    bold (**Records and the garden log**, level 7, as the roadmap uses them). Else None."""
    stripped = line.strip()
    markdown = re.match(r"^(#{1,6})\s+(.*?)\s*#*$", stripped)
    if markdown:
        return len(markdown.group(1)), _plain(markdown.group(2))
    bold = re.match(r"^\*\*(.+?)\*\*:?$", stripped)
    if bold:
        return 7, _plain(bold.group(1))
    return None


def _plain(text):
    return re.sub(r"[*_`]", "", text).strip().rstrip(":").strip()


def _matching(title):
    """A heading as it's matched: without leading symbols (the roadmap's ▶ and 🗂️), any case."""
    return re.sub(r"^\W+", "", _plain(title)).lower()


def find_section(body, heading):
    """(first line, line after the last) of the section whose heading is `heading` (any case; its start will do
    when only one heading starts that way). It runs to the next heading of the same level or higher."""
    lines = body.split("\n")
    wanted = _matching(heading)
    headings = [(index, _heading(line)) for index, line in enumerate(lines) if _heading(line)]

    exact = [(index, found) for index, found in headings if _matching(found[1]) == wanted]
    starting = [(index, found) for index, found in headings if _matching(found[1]).startswith(wanted)]
    matches = exact or starting
    if not matches:
        raise GardenError("no heading %r on the roadmap. Its headings: %s"
                          % (heading, "; ".join(found[1] for index, found in headings)))
    if len(matches) > 1:
        raise GardenError("%r is the start of %d headings: %s. Say which."
                          % (heading, len(matches), "; ".join(found[1] for index, found in matches)))

    start, (level, title) = matches[0]
    end = len(lines)
    for index, found in headings:
        if index > start and found[0] <= level:
            end = index
            break
    return start, end


def section_text(body, heading):
    """The heading's line and everything under it, as it is on the roadmap."""
    start, end = find_section(body, heading)
    return "\n".join(body.split("\n")[start:end]).strip("\n")


def section_title(body, heading):
    start, end = find_section(body, heading)
    return _heading(body.split("\n")[start])[1]


def archive_section(body, heading, archived_to, on_date):
    """The roadmap with the section replaced by one line pointing to where it went."""
    start, end = find_section(body, heading)
    lines = body.split("\n")
    title = _heading(lines[start])[1]
    pointer = "**%s**: archived to #%d on %s." % (title, archived_to, on_date)
    kept_after = lines[end:]
    return "\n".join(lines[:start] + [pointer, ""] + kept_after).rstrip("\n") + "\n"


def archive_ticket_body(title, section, on_date, roadmap=ROADMAP):
    """The body of a new audit ticket: the three sections every ticket has, then the section as it was."""
    return "\n".join([
        "## User story",
        "",
        "As @hesco, I want this finished audit kept where it won't be lost, and off the roadmap (#%d), so the roadmap"
        " stays short (@hesco, 2026-12-12, #235)." % roadmap,
        "",
        "## Steps to reproduce",
        "",
        "None: an archive. The section below was on #%d until %s, as it is here." % (roadmap, on_date),
        "",
        "## Anticipated acceptance tests",
        "",
        "- [x] The section is kept here as it was, and #%d points to this ticket." % roadmap,
        "",
        "## %s (archived from #%d on %s)" % (title, roadmap, on_date),
        "",
        section,
        "",
    ])


# ---------------------------------------------------------------------------------------------- GitHub
def closed_numbers():
    """Every closed ticket and pull request in the repository (the issues list holds both)."""
    closed = set()
    page = 1
    while True:
        batch = github.request("GET", "repos/%s/issues?state=closed&per_page=100&page=%d" % (github.REPOSITORY, page))
        if not batch:
            return closed
        closed.update(item["number"] for item in batch)
        page += 1


def issue_body(number):
    return (github.request("GET", "repos/%s/issues/%d" % (github.REPOSITORY, number)) or {}).get("body") or ""


def set_issue_body(number, body):
    github.request("PATCH", "repos/%s/issues/%d" % (github.REPOSITORY, number), {"body": body})


def new_archive_ticket(title, body):
    """A closed ticket labelled `roadmap`, holding the archive. Returns its number."""
    created = github.request("POST", "repos/%s/issues" % github.REPOSITORY,
                             {"title": title, "body": body, "labels": [LABEL]})
    github.request("PATCH", "repos/%s/issues/%d" % (github.REPOSITORY, created["number"]),
                   {"state": "closed", "state_reason": "completed"})
    return created["number"]


def add_comment(number, text):
    github.request("POST", "repos/%s/issues/%d/comments" % (github.REPOSITORY, number), {"body": text})


def today():
    return datetime.date.today().isoformat()
