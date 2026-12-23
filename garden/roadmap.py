"""The roadmap (#81) kept current (#235): closed tickets and pull requests struck through, finished audits archived.

@hesco, 2026-12-12: "Can we set up the roadmap so its updated by overstriking tickets and pull requests as they are
closed. Then when an audit's responses have been completed, I want to archive that work on an audit ticket where that
work does not get lost, but we get to declutter the pinned #81."

@hesco, 2026-12-18 20:15 (#365): "I never want to open a ticket in that queue which is not waiting on me to make a
decision or further describe the application and how it should operate." So "Waiting on you" is rebuilt from the
tickets themselves: open, an unchecked Questions on Design box, and not labeled phone_client_ios.

The text work is plain functions (strike_closed, find_section, archive_section, rewrite_waiting, plan_waiting) that
take and return text, so they are tested offline; the GitHub calls are kept apart (closed_numbers, issue_body, ...), through garden/github.py.
"""
import datetime
import re
import subprocess

from . import github
from .db import GardenError

ROADMAP = 81
LABEL = "roadmap"
MAINTAINER = "hesco"

# Kept off the roadmap altogether, open questions or not; the roadmap links to the label's list instead (#365).
HIDDEN_LABEL = "phone_client_ios"
EXCLUSIVE_LABELS = ("phone_client_android", "phone_client_ios")

WAITING_ANCHOR = '<a id="waiting"></a>'
NEW_GROUP = "New today"

# A ticket's Questions on Design, in every spelling the tickets use ("**Q3.**", "**Q3. Where:**", "**Q3 (from #85).**"):
# "- [ ] **Q3..." open, "- [x] **Q3..." answered.
OPEN_QUESTION = re.compile(r"^\s*- \[ \] \*\*(Q\d+)\b", re.M)
ANSWERED_QUESTION = re.compile(r"^\s*- \[[xX]\] \*\*(Q\d+)\b", re.M)

# A ticket's line in a list: "- #366 (...)", struck or not.
LISTED_TICKET = re.compile(r"^- (?:~~)?#(\d+)\b")

LAST_UPDATED = re.compile(r"\*\*Last updated:\*\*[^\n]*")

# The sections whose lists hold only what is still to do; done items are removed from them, not struck (#378).
PRUNED_SECTIONS = ("merges", "next", "tickets", "prs", "claude")

# Where work lands before master (@hesco, 2026-12-18), and the roadmap's list of what each carries into master (#415).
CLIENT_BRANCHES = ("desktop_client", "phone_client", "cli_client", "add_seed")
CUT_FROM = {"add_seed": "cli_client"}
MERGES_ANCHOR = '<a id="merges"></a>'
CARRIED_HEADING = "### Carried into master by the next merge of `%s`"
MERGE_SUBJECT = re.compile(r"^Merge pull request #(\d+) from [^/\s]+/(\S+)")
BRANCH_TICKET = re.compile(r"^issue-(\d+)(?:-|$)")
KEPT_SUBSECTIONS = ("Done since",)

# Work that is @hesco's though no pull request or question leads it (#419): "(yours)" anywhere in the item's line.
YOURS = "(yours)"
NEXT_ANCHOR = "next"
CLAUDE_ANCHOR = "claude"
NONE_OPEN = "- (none open)"

# A list item: "- ...", "1. ...", indented or not.
LIST_ITEM = re.compile(r"^(\s*)(?:[-*]|\d+\.) ")
ANY_REFERENCE = re.compile(r"#(\d+)\b")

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


# A pull request's dependency lines (#422): its "Stacked" section, and any line naming what to merge first.
DEPENDENCY_LINE = re.compile(r"[Mm]erge (~~)?#\d|[Ss]tacked on")
STACKED_HEADING = re.compile(r"^#{2,6}\s+Stacked\b")


def strike_dependencies(body, closed):
    """A pull request's description with every #N in `closed` struck through in its dependency lines only (#422):
    the lines under a "Stacked" heading, and lines saying "Merge #N ... first" or "stacked on #N". Returns (new body,
    the numbers struck)."""
    lines = body.split("\n")
    struck = []
    in_stacked_section = False

    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("#") and _heading(line):
            in_stacked_section = bool(STACKED_HEADING.match(stripped))
            continue
        if in_stacked_section or DEPENDENCY_LINE.search(line):
            lines[index], struck_here = strike_closed(line, closed)
            struck.extend(struck_here)

    return "\n".join(lines), sorted(set(struck))


def open_pull_requests():
    """Every open pull request: [{number, body}]."""
    pull_requests = []
    page = 1
    while True:
        batch = github.request("GET", "repos/%s/issues?state=open&per_page=100&page=%d" % (github.REPOSITORY, page))
        if not batch:
            return pull_requests
        pull_requests.extend({"number": item["number"], "body": item.get("body") or ""}
                             for item in batch if "pull_request" in item)
        page += 1


def set_pull_request_body(number, body):
    github.request("PATCH", "repos/%s/pulls/%d" % (github.REPOSITORY, number), {"body": body})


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


# ---------------------------------------------------------------------------------------------- waiting on @hesco
def open_questions(ticket_body):
    """["Q1", "Q4"]: the ticket's Questions on Design still unchecked."""
    return OPEN_QUESTION.findall(ticket_body or "")


def answered_questions(ticket_body):
    return ANSWERED_QUESTION.findall(ticket_body or "")


def waiting_section(body):
    """(first line, line after the last) of "Waiting on you": from its anchor to the next anchor."""
    lines = body.split("\n")
    starts = [index for index, line in enumerate(lines) if line.strip() == WAITING_ANCHOR]
    if not starts:
        raise GardenError("The roadmap has no %s anchor, so there is no Waiting on you section to keep." % WAITING_ANCHOR)

    first = starts[0]
    for index in range(first + 1, len(lines)):
        if lines[index].strip().startswith("<a id="):
            return first, index
    return first, len(lines)


def rewrite_waiting(body, waiting):
    """The roadmap with "Waiting on you" holding exactly the tickets in `waiting` ({number: ["Q1", ...]}).

    A ticket already listed keeps its line and its group; one no longer waiting loses its line; a new one goes under
    "New today", naming its open questions. A group left with no tickets loses its heading. Returns (new body, numbers
    added, numbers removed)."""
    lines = body.split("\n")
    first, end = waiting_section(body)
    section = lines[first:end]

    kept, listed, removed = _drop_tickets_not_waiting(section, waiting)
    added = sorted(number for number in waiting if number not in listed)
    kept = _add_new_tickets(kept, added, waiting)
    kept = _drop_empty_groups(kept)

    new_lines = lines[:first] + kept + lines[end:]
    return "\n".join(new_lines), added, sorted(removed)


def _drop_tickets_not_waiting(section, waiting):
    """(the section's lines without tickets that aren't waiting, the numbers still listed, the numbers dropped)."""
    kept = []
    listed = set()
    removed = set()

    for line in section:
        match = LISTED_TICKET.match(line)
        if not match:
            kept.append(line)
            continue

        number = int(match.group(1))
        if number in waiting and number not in listed:
            kept.append(line)
            listed.add(number)
        else:
            removed.add(number)

    return kept, listed, removed - listed


def _add_new_tickets(section, added, waiting):
    """The section with a line for each new ticket under "New today" (the group is made when it isn't there)."""
    if not added:
        return section

    new_lines = ["- #%d (open: %s)" % (number, ", ".join(waiting[number])) for number in added]
    headings = [index for index, line in enumerate(section) if _heading(line) == (7, NEW_GROUP)]

    if headings:
        insert_at = headings[0] + 1
        while insert_at < len(section) and not section[insert_at].strip():
            insert_at += 1
        return section[:insert_at] + new_lines + section[insert_at:]

    first_group = next((index for index, line in enumerate(section) if index > 0 and _heading(line)
                        and _heading(line)[0] == 7), len(section))
    group = ["**%s**" % NEW_GROUP, ""] + new_lines + [""]
    return section[:first_group] + group + section[first_group:]


def _drop_empty_groups(section):
    """The section without bold group headings that have no ticket under them any more."""
    kept = []
    index = 0
    while index < len(section):
        line = section[index]
        heading = _heading(line)
        if heading and heading[0] == 7:
            following = index + 1
            while following < len(section) and not _heading(section[following]) \
                    and not section[following].strip().startswith("<a id="):
                following += 1
            has_ticket = any(LISTED_TICKET.match(item) for item in section[index + 1:following])
            if not has_ticket:
                index = following
                continue
        kept.append(line)
        index += 1
    return _squeeze_blank_lines(kept)


def _squeeze_blank_lines(lines):
    squeezed = []
    for line in lines:
        if not line.strip() and squeezed and not squeezed[-1].strip():
            continue
        squeezed.append(line)
    return squeezed


def stamp_updated(body, moment):
    """The body with its "**Last updated:**" line set to `moment` (text); unchanged when it has none."""
    return LAST_UPDATED.sub("**Last updated:** %s." % moment, body, count=1)


def plan_waiting(tickets, maintainer=MAINTAINER):
    """What keeping "Waiting on you" means for these tickets ([{number, body, labels, assignees}]).

    Returns {"waiting": {number: open questions}, "assign": [...], "unassign": [...], "both_labels": [...]}:
    waiting: open, not hidden, with an unchecked question; assign: waiting and not yet assigned to the maintainer;
    unassign: assigned to the maintainer with every question answered; both_labels: carrying both phone platforms."""
    waiting = {}
    assign = []
    unassign = []
    both_labels = []

    for ticket in tickets:
        labels = set(ticket.get("labels") or ())
        assigned = maintainer in (ticket.get("assignees") or ())
        unanswered = open_questions(ticket.get("body"))

        if all(label in labels for label in EXCLUSIVE_LABELS):
            both_labels.append(ticket["number"])
        if HIDDEN_LABEL in labels:
            continue

        if unanswered:
            waiting[ticket["number"]] = unanswered
            if not assigned:
                assign.append(ticket["number"])
        elif assigned and answered_questions(ticket.get("body")):
            unassign.append(ticket["number"])

    return {"waiting": waiting, "assign": sorted(assign), "unassign": sorted(unassign),
            "both_labels": sorted(both_labels)}


# ---------------------------------------------------------------------------------------------- pruning what's done
def leading_references(item_line):
    """The tickets an item is about: the #N it starts with, before its first "(" or ":" (markup and strikes ignored)."""
    text = LIST_ITEM.sub("", item_line, count=1)
    text = text.replace("**", "").replace("~~", "")
    lead = re.split(r"\s\(|:\s|:$", text, maxsplit=1)[0]
    return [int(number) for number in ANY_REFERENCE.findall(lead)]


def prune_closed(body, closed, keep_carried=False):
    """The roadmap without the list items whose leading tickets are all closed, in PRUNED_SECTIONS (but not their
    KEPT_SUBSECTIONS). keep_carried: leave the Carried into master lists alone, for rewrite_carried to rebuild, so
    they aren't reported as removed (#415). Returns (new body, the numbers removed)."""
    lines = body.split("\n")
    removed = set()
    kept = []
    in_pruned_section = False
    in_kept_subsection = False
    skip_deeper_than = None

    for line in lines:
        stripped = line.strip()

        if stripped.startswith("<a id="):
            anchor = re.search(r'id="([^"]+)"', stripped)
            in_pruned_section = bool(anchor) and anchor.group(1) in PRUNED_SECTIONS
            in_kept_subsection = False
            skip_deeper_than = None
        elif stripped.startswith("#"):
            heading = _heading(line)
            if heading and heading[0] >= 3:
                in_kept_subsection = any(heading[1].startswith(name) for name in KEPT_SUBSECTIONS)
                if keep_carried and stripped.startswith(CARRIED_HEADING.split("`")[0]):
                    in_kept_subsection = True
                skip_deeper_than = None

        if skip_deeper_than is not None:
            indent = len(line) - len(line.lstrip())
            if stripped and indent > skip_deeper_than:
                continue
            skip_deeper_than = None

        item = LIST_ITEM.match(line)
        if item and in_pruned_section and not in_kept_subsection:
            references = leading_references(line)
            if references and all(number in closed for number in references):
                removed.update(references)
                skip_deeper_than = len(item.group(1))
                continue

        kept.append(line)

    kept = _renumber(kept)
    kept = _mark_empty_groups(kept)
    return "\n".join(kept), sorted(removed)


def _renumber(lines):
    """Numbered lists counted 1, 2, 3 again after items were removed (each run of items at one indent)."""
    renumbered = []
    counters = {}
    for line in lines:
        match = re.match(r"^(\s*)(\d+)\. ", line)
        if match:
            indent = len(match.group(1))
            counters = {depth: count for depth, count in counters.items() if depth <= indent}
            counters[indent] = counters.get(indent, 0) + 1
            renumbered.append("%s%d. %s" % (match.group(1), counters[indent], line[match.end():]))
            continue
        if line.strip() and not line.startswith(" ") and not LIST_ITEM.match(line):
            counters = {}
        renumbered.append(line)
    return renumbered


def _mark_empty_groups(lines):
    """A heading in a pruned section with no list item anywhere under it (up to the next heading of its level or
    higher) gets "(none open)"."""
    marked = []
    in_pruned_section = False
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("<a id="):
            anchor = re.search(r'id="([^"]+)"', stripped)
            in_pruned_section = bool(anchor) and anchor.group(1) in PRUNED_SECTIONS
        marked.append(line)

        heading = _heading(line) if stripped else None
        if in_pruned_section and heading and heading[0] >= 3 and not _has_items_under(lines, index, heading[0]):
            marked.extend(["", NONE_OPEN])
    return marked


def _has_items_under(lines, heading_index, level):
    for line in lines[heading_index + 1:]:
        if line.strip().startswith("<a id="):
            return False
        heading = _heading(line) if line.strip() else None
        if heading and heading[0] <= level:
            return False
        if LIST_ITEM.match(line):
            return True
    return False


# ---------------------------------------------------------------------------------------------- whose turn it is
def move_bare_tickets(body, open_pull_requests, open_question_tickets):
    """The roadmap with each item of Your next actions that leads with only tickets, none of them with an open
    question and none a pull request, moved to Claude: working on now, under the same branch's group (#419).
    Items that lead with no number, or say "(yours)", stay. Returns (new body, [the moved items' leading numbers])."""
    if '<a id="%s"' % CLAUDE_ANCHOR not in body:
        return body, []

    waits_on_maintainer = set(open_pull_requests) | set(open_question_tickets)
    lines = body.split("\n")
    kept = []
    moved = []
    section = None
    branch = None
    moving_deeper_than = None

    for line in lines:
        stripped = line.strip()

        anchor = re.search(r'<a id="([^"]+)"', stripped)
        if anchor:
            section = anchor.group(1)
            branch = None
        heading = _heading(line) if stripped.startswith("#") else None
        if heading and heading[0] >= 3:
            branch = stripped.lstrip("#").strip()
            moving_deeper_than = None

        if moving_deeper_than is not None:
            indent = len(line) - len(line.lstrip())
            if stripped and indent > moving_deeper_than:
                moved[-1]["lines"].append(line[moving_deeper_than:])
                continue
            moving_deeper_than = None

        item = LIST_ITEM.match(line)
        if item and section == NEXT_ANCHOR and not item.group(1) and _is_bare_ticket(line, waits_on_maintainer):
            moved.append({"branch": branch, "numbers": item_tickets(line), "lines": [line[len(item.group(0)):]]})
            moving_deeper_than = len(item.group(1))
            continue

        kept.append(line)

    if not moved:
        return body, []

    new_body = "\n".join(_mark_empty_groups(_renumber(kept)))
    for item in moved:
        new_body = _add_to_claude_queue(new_body, item["branch"], item["lines"])
    return new_body, [number for item in moved for number in item["numbers"]]


def item_tickets(item_line):
    """What an item of Your next actions is about: its leading tickets, or, when it leads with words in bold
    ("**Curate photos for the shipped varieties (#364)**"), the tickets inside that bold title."""
    references = leading_references(item_line)
    if references:
        return references
    bold_title = re.match(r"\*\*(.+?)\*\*", LIST_ITEM.sub("", item_line, count=1).strip())
    return [int(number) for number in ANY_REFERENCE.findall(bold_title.group(1))] if bold_title else []


def _is_bare_ticket(item_line, waits_on_maintainer):
    references = item_tickets(item_line)
    if not references or YOURS in item_line:
        return False
    return not any(number in waits_on_maintainer for number in references)


def _branch_key(group_title):
    """What a group is about, for matching @hesco's group with Claude's: "cli_client: the cli-driven ..." and
    "**cli_client: the cli-driven ...**" are both "cli_client"; "Infrastructure" is "infrastructure"."""
    plain = group_title.replace("*", "").strip()
    return re.split(r"[:\s]", plain, maxsplit=1)[0].lower()


def _add_to_claude_queue(body, branch, item_lines):
    """The body with item_lines at the end of the Claude: working on now group for branch (a new group at the end of
    the section when there's none)."""
    lines = body.split("\n")
    start = next((index for index, line in enumerate(lines) if '<a id="%s"' % CLAUDE_ANCHOR in line), None)
    if start is None:
        raise GardenError("The roadmap has no %s anchor, so there is no Claude: working on now to move items to."
                          % CLAUDE_ANCHOR)
    end = next((index for index in range(start + 1, len(lines)) if lines[index].strip().startswith("<a id=")),
               len(lines))
    while end > start + 1 and (not lines[end - 1].strip() or lines[end - 1].strip() == "---"):
        end -= 1

    key = _branch_key(branch or "")
    group = next((index for index in range(start, end)
                  if re.match(r"^\*\*[^*]+\*\*", lines[index].strip()) and _branch_key(lines[index]) == key), None)
    if group is None:
        insertion = ["", "**%s**" % (branch or "Moved from your next actions"), "", "- " + item_lines[0]] + item_lines[1:]
        return "\n".join(lines[:end] + insertion + lines[end:])

    group_end = group + 1
    while group_end < end and not re.match(r"^\*\*[^*]+\*\*", lines[group_end].strip()):
        group_end += 1
    while group_end > group + 1 and not lines[group_end - 1].strip():
        group_end -= 1
    group_lines = [line for line in lines[group + 1:group_end] if line.strip() != NONE_OPEN]
    item_lines = [_list_marker(group_lines) + item_lines[0]] + item_lines[1:]
    return "\n".join(lines[:group + 1] + group_lines + item_lines + lines[group_end:])


def _list_marker(group_lines):
    """The next item's marker in this group: the next number when its items are numbered, else "- "."""
    numbers = [int(match.group(1)) for match in (re.match(r"^(\d+)\. ", line) for line in group_lines) if match]
    return "%d. " % (max(numbers) + 1) if numbers else "- "


def waiting_on_maintainer():
    """(open pull requests, open tickets with an unchecked Questions on Design box), from GitHub (#419)."""
    pull_requests = set()
    questions = set()
    page = 1
    while True:
        batch = github.request("GET", "repos/%s/issues?state=open&per_page=100&page=%d" % (github.REPOSITORY, page))
        if not batch:
            return pull_requests, questions
        for item in batch:
            if "pull_request" in item:
                pull_requests.add(item["number"])
            elif open_questions(item.get("body")):
                questions.add(item["number"])
        page += 1


# ---------------------------------------------------------------------------------------------- carried into master
def parse_merges(log_subjects):
    """[(pull request, ticket or None)] from `git log --merges --format=%s` subjects, in the order given. The ticket is
    the one the pull request's branch names (issue-317-gh-auth: 317)."""
    merges = []
    for subject in log_subjects.splitlines():
        merge = MERGE_SUBJECT.match(subject.strip())
        if not merge:
            continue
        ticket = BRANCH_TICKET.match(merge.group(2))
        merges.append((int(merge.group(1)), int(ticket.group(1)) if ticket else None))
    return merges


def fetch_origin(repo, remote="origin"):
    """Bring the remote's branches up to date, so the carried lists are current (#415)."""
    try:
        subprocess.run(["git", "-C", repo, "fetch", "--quiet", remote], check=True, capture_output=True, text=True)
    except (OSError, subprocess.CalledProcessError) as problem:
        raise GardenError("git fetch %s failed in %s: %s" % (remote, repo, getattr(problem, "stderr", "") or problem))


def branch_exists(repo, remote, branch):
    """True when remote/branch is known to git: a branch not made yet (add_seed in an old clone) is skipped, not an
    error (rule 9)."""
    result = subprocess.run(["git", "-C", repo, "rev-parse", "--verify", "--quiet", "%s/%s" % (remote, branch)],
                            capture_output=True, text=True)
    return result.returncode == 0


def not_carried_by_its_source(repo, remote, branch):
    """git log's exclusion for a branch cut from another client branch (add_seed from cli_client, #512): what the
    source branch carries is listed under it, not twice."""
    source = CUT_FROM.get(branch)
    if not source or not branch_exists(repo, remote, source):
        return []
    return ["^%s/%s" % (remote, source)]


def carried_into_master(repo, remote="origin"):
    """{branch: [(pull request, ticket)]}: the pull requests merged into each client branch and not yet into master.
    Raises GardenError when git or the branches can't be read; the caller goes on without them (rule 9)."""
    carried = {}
    for branch in CLIENT_BRANCHES:
        if not branch_exists(repo, remote, branch):
            continue
        log_range = ["%s/master..%s/%s" % (remote, remote, branch)] + not_carried_by_its_source(repo, remote, branch)
        result = subprocess.run(["git", "-C", repo, "log", "--merges", "--format=%s"] + log_range,
                                capture_output=True, text=True)
        if result.returncode != 0:
            raise GardenError("can't read %s/%s with git: %s" % (remote, branch, result.stderr.strip()))
        merges = parse_merges(result.stdout)

        # As in @hesco's pipe: the issue-N branches merged into the client branch and not into master, for work that
        # arrived without a pull request's merge commit (a stacked chain merged branch into branch).
        exclusions = not_carried_by_its_source(repo, remote, branch)
        not_from_source = [["--no-merged", exclusion[1:]] for exclusion in exclusions]
        listed = subprocess.run(["git", "-C", repo, "branch", "-r", "--merged", "%s/%s" % (remote, branch),
                                 "--no-merged", "%s/master" % remote] + sum(not_from_source, [])
                                + ["--list", "%s/issue-*" % remote],
                                capture_output=True, text=True)
        known = {ticket for pull_request, ticket in merges}
        for line in listed.stdout.splitlines():
            ticket = BRANCH_TICKET.match(line.strip()[len(remote) + 1:])
            if ticket and int(ticket.group(1)) not in known:
                known.add(int(ticket.group(1)))
                merges.append((None, int(ticket.group(1))))
        carried[branch] = merges
    return carried


def carried_numbers(carried):
    """Every pull request and ticket carried: done, as far as the to-do lists go."""
    numbers = set()
    for merges in carried.values():
        for pull_request, ticket in merges:
            numbers.update(number for number in (pull_request, ticket) if number)
    return numbers


def carried_lines(branch, merges):
    """The roadmap's list for one branch: a ticket per line (its pull request after it), by ticket number."""
    lines = [CARRIED_HEADING % branch, ""]
    by_ticket = {}
    for pull_request, ticket in merges:
        by_ticket.setdefault(ticket, []).append(pull_request)
    for ticket in sorted(by_ticket, key=lambda number: (number is None, number or 0)):
        pulls = ", ".join("#%d" % number for number in sorted(number for number in by_ticket[ticket] if number))
        if ticket and pulls:
            lines.append("- #%d (in %s)" % (ticket, pulls))
        elif ticket:
            lines.append("- #%d" % ticket)
        else:
            lines.append("- %s (no ticket)" % pulls)
    if len(lines) == 2:
        lines.append("- (nothing yet)")
    return lines


def rewrite_carried(body, carried):
    """The roadmap with its Where work merges section's lists rebuilt from carried: everything from the first ###
    heading under that anchor to the next anchor is replaced. Unchanged when the anchor isn't there."""
    lines = body.split("\n")
    if MERGES_ANCHOR not in [line.strip() for line in lines]:
        return body

    start = [line.strip() for line in lines].index(MERGES_ANCHOR)
    end = next((index for index in range(start + 1, len(lines)) if lines[index].strip().startswith("<a id=")),
               len(lines))
    first_list = next((index for index in range(start, end) if lines[index].startswith("### ")), end)

    tail = lines[first_list:end]
    while tail and tail[-1].strip() in ("", "---"):
        tail.pop()
    separator = lines[first_list + len(tail):end]

    generated = []
    for branch in CLIENT_BRANCHES:
        generated += carried_lines(branch, carried.get(branch, [])) + [""]
    return "\n".join(lines[:first_list] + generated[:-1] + separator + lines[end:])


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


def open_tickets():
    """Every open ticket, not pull requests: [{number, title, body, labels, assignees}]."""
    tickets = []
    page = 1
    while True:
        batch = github.request("GET", "repos/%s/issues?state=open&per_page=100&page=%d" % (github.REPOSITORY, page))
        if not batch:
            return tickets
        for item in batch:
            if "pull_request" in item:
                continue
            tickets.append({"number": item["number"], "title": item.get("title") or "", "body": item.get("body") or "",
                            "labels": [label["name"] for label in item.get("labels") or ()],
                            "assignees": [person["login"] for person in item.get("assignees") or ()]})
        page += 1


def assign(number, login=MAINTAINER):
    github.request("POST", "repos/%s/issues/%d/assignees" % (github.REPOSITORY, number), {"assignees": [login]})


def unassign(number, login=MAINTAINER):
    github.request("DELETE", "repos/%s/issues/%d/assignees" % (github.REPOSITORY, number), {"assignees": [login]})


def issue_body(number):
    return (github.request("GET", "repos/%s/issues/%d" % (github.REPOSITORY, number)) or {}).get("body") or ""


def set_issue_body(number, body):
    github.request("PATCH", "repos/%s/issues/%d" % (github.REPOSITORY, number), {"body": body})


def new_archive_ticket(title, body):
    """A closed ticket labeled `roadmap`, holding the archive. Returns its number."""
    created = github.request("POST", "repos/%s/issues" % github.REPOSITORY,
                             {"title": title, "body": body, "labels": [LABEL]})
    github.request("PATCH", "repos/%s/issues/%d" % (github.REPOSITORY, created["number"]),
                   {"state": "closed", "state_reason": "completed"})
    return created["number"]


def add_comment(number, text):
    github.request("POST", "repos/%s/issues/%d/comments" % (github.REPOSITORY, number), {"body": text})


def today():
    return datetime.date.today().isoformat()


def now_on_the_roadmap():
    """The time as the roadmap writes it: "2026-12-18, 23:40 ET" (the maintainer's clock), UTC without zoneinfo."""
    try:
        from zoneinfo import ZoneInfo
        moment = datetime.datetime.now(ZoneInfo("America/New_York"))
        return moment.strftime("%Y-%m-%d, %H:%M ET")
    except Exception:
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d, %H:%M UTC")
