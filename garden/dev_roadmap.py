"""`garden dev roadmap prune|strike|waiting|archive|carried`: keep the roadmap (#81) current (#235, #365, #378).

    garden dev roadmap prune                       # remove what's merged or closed from the to-do lists
    garden dev roadmap prune --dry-run             # say what would go; change nothing

    garden dev roadmap strike                      # strike through every closed ticket and PR the roadmap mentions
    garden dev roadmap strike --dry-run            # say what would be struck; change nothing
    garden dev roadmap waiting                     # "Waiting on you": exactly the tickets with open questions
    garden dev roadmap waiting --dry-run           # say what would change; change nothing
    garden dev roadmap archive "Ticket audit"      # move a finished audit to a new, closed audit ticket
    garden dev roadmap archive "Ticket audit" --to 142    # ... or into an existing ticket, as a comment
    garden dev roadmap carried                     # what each client branch carries into master, from git
    garden dev roadmap carried --fetch             # ... after fetching origin first

`prune` and `strike` run by themselves whenever a ticket or pull request closes, on every push to master and the
client branches, and once a day; `waiting` whenever a ticket is opened, edited, labeled, closed or reopened
(.github/workflows/roadmap.yml).

`prune` removes every list item whose leading tickets (the #N it starts with) are all done, from Your next actions,
Open pull requests, Open tickets by kind and Claude: working on now; "Done since" stays. Done means closed, or merged
into cli_client, desktop_client, phone_client or add_seed and waiting there for master (#415): such a ticket stays open, but
nothing is left for @hesco to do on it but merge the branch. Those are listed apart, under Where work merges, in
"Carried into master by the next merge of …", rebuilt each time from git: the pull requests merged into the branch
since master (git log --merges origin/master..origin/BRANCH) and the issue-N branches merged into it. `strike` then
strikes through the closed mentions that are left anywhere. An item of Your next actions led only by tickets with
no pull request and no open question is Claude's to build: prune moves it to Claude: working on now (#419).

`waiting` lists every open ticket with an unchecked Questions on Design box (never one labeled phone_client_ios),
assigns @hesco to it, unassigns @hesco from any whose questions are all answered, and sets "Last updated".

`carried` prints those same lists, the ones prune writes under Where work merges, without touching the roadmap:
offline, from your checkout's origin/* branches (--fetch brings them up to date first; --repo DIR to read another
checkout).

`archive` is for when an audit's responses are all in and @hesco says so: the section moves, whole, to the audit
ticket (labeled `roadmap`), and the roadmap keeps one line pointing to it.

Through `gh` when it's signed in, else GITHUB_TOKEN. `--body FILE` works on a saved copy instead of #81, offline
(with `--closed N,N` for prune and strike, `--tickets FILE` for waiting), and prints the result; with --dry-run, what would
change instead.
"""
import argparse
import json

from . import paths, roadmap
from .cli import NOTHING, OK
from .db import GardenError

TARGET, NAME, HELP = ("dev", "roadmap",
                      "keep the roadmap current: remove what's done, strike what's closed, list what waits on @hesco")
FORMATTER = argparse.RawDescriptionHelpFormatter


def add_arguments(parser):
    parser.add_argument("--issue", type=int, default=roadmap.ROADMAP, metavar="N",
                        help="the roadmap's issue number (default %d)" % roadmap.ROADMAP)
    parser.add_argument("--body", metavar="FILE", help="work on this saved copy instead, offline; print the result")
    actions = parser.add_subparsers(dest="action", metavar="ACTION", required=True)

    prune = actions.add_parser("prune", help="remove merged and closed items from the to-do lists")
    prune.add_argument("--closed", metavar="N,N", help="with --body: the numbers to treat as closed")
    prune.add_argument("--prs", metavar="N,N", help="with --body: the open pull requests (#419)")
    prune.add_argument("--questions", metavar="N,N", help="with --body: the tickets with an open question (#419)")

    strike = actions.add_parser("strike", help="strike through every closed ticket and pull request it mentions")
    strike.add_argument("--closed", metavar="N,N", help="with --body: the numbers to treat as closed")

    waiting = actions.add_parser("waiting", help="rebuild Waiting on you from the tickets' open questions")
    waiting.add_argument("--tickets", metavar="FILE",
                         help="with --body: the open tickets, as JSON [{number, body, labels, assignees}]")

    archive = actions.add_parser("archive", help="move a finished audit's section to an audit ticket")
    archive.add_argument("heading", help="the section's heading (its start will do)")
    archive.add_argument("--to", type=int, metavar="N", help="add it to ticket N as a comment, not a new ticket")
    archive.add_argument("--title", help="the new ticket's title (default: \"Audit archive: HEADING (DATE)\")")
    archive.add_argument("--number", type=int, default=0, metavar="N",
                         help="with --body: the archive ticket's number to point to (default: N, as a placeholder)")
    carried = actions.add_parser("carried", help="list what each client branch carries into master, from git")
    carried.add_argument("--fetch", action="store_true", help="git fetch origin first")
    carried.add_argument("--repo", metavar="DIR", help="the checkout to read (default: garden's own code)")

    for action in (prune, strike, waiting, archive):              # --dry-run after the action too, as everywhere else in garden
        action.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS,
                            help="say what would change; change nothing")


def run(a, out):
    if a.action == "carried":
        lists = carried_lists(a.repo or paths.code_root(), fetch=a.fetch)
        out.raw("\n\n".join(lists) + "\n")
        return OK

    body = _read(a.body) if a.body else roadmap.issue_body(a.issue)
    if a.action == "prune":
        closed = _numbers(a.closed) if a.body else None
        # With --body, offline and exact: only the numbers given count as done, not what git says the branches hold.
        carried = {} if a.body else None
        waits_on_you = None
        if a.body:
            given = a.prs is not None or a.questions is not None
            waits_on_you = (_numbers(a.prs or ""), _numbers(a.questions or "")) if given else False
        new_body, removed = prune(a.issue, body, closed, write=not (a.body or a.dry_run), carried=carried,
                                  waits_on_you=waits_on_you, say=out.info)
        return print_prune(out, a.issue, new_body, removed, as_body=bool(a.body), dry_run=a.dry_run,
                           changed=new_body != body)

    if a.action == "strike":
        closed = _numbers(a.closed) if a.body else None
        new_body, struck = strike(a.issue, body, closed, write=not (a.body or a.dry_run))
        if not a.body:
            try:
                pull_request_changes = strike_pull_request_dependencies(write=not a.dry_run)
            except GardenError as problem:
                out.info("Open pull requests' dependency lines weren't checked: %s" % problem)
                pull_request_changes = []
            for number, struck_there in pull_request_changes:
                verb = "Would strike" if a.dry_run else "Struck"
                out.info("%s %s in #%d's dependencies" % (verb, ", ".join("#%d" % n for n in struck_there), number))
        return print_strike(out, a.issue, new_body, struck, as_body=bool(a.body), dry_run=a.dry_run)

    if a.action == "waiting":
        tickets = _tickets_from(a.tickets) if a.body else None
        result = waiting(a.issue, body, tickets, write=not (a.body or a.dry_run))
        return print_waiting(out, a.issue, result, as_body=bool(a.body), dry_run=a.dry_run)

    moved = archive(a.issue, body, a.heading, to=a.to, title=a.title, placeholder=a.number,
                    write=not (a.body or a.dry_run))
    return print_archive(out, a.issue, moved, as_body=bool(a.body), dry_run=a.dry_run, to=a.to)


def carried_lists(repo, fetch=False):
    """[one Markdown list per client branch]: what its next merge carries into master (#415), as prune writes it."""
    if fetch:
        roadmap.fetch_origin(repo)

    merges_by_branch = roadmap.carried_into_master(repo)
    return ["\n".join(roadmap.carried_lines(branch, merges)) for branch, merges in merges_by_branch.items()]


def prune(issue, body, closed=None, write=True, carried=None, waits_on_you=None, say=None):
    """(the roadmap without the merged and closed items of its to-do lists, the numbers removed). closed: the numbers
    to treat as closed (default: GitHub's). carried: {branch: [(pull request, ticket)]} merged into a client branch
    and not yet master (default: from git, #415); they leave the to-do lists too, and the Where work merges lists are
    rebuilt from them. waits_on_you: (open pull requests, tickets with an open question), default GitHub's, or
    False to leave Your next actions as it is; an item there led by tickets in neither moves to Claude's queue
    (#419). Writes it to the issue when write and something changed."""
    if closed is None:
        closed = roadmap.closed_numbers()
    if carried is None:
        try:
            carried = roadmap.carried_into_master(paths.code_root())
        except GardenError as problem:
            if say:
                say("The lists of what master is waiting for weren't rebuilt: %s" % problem)
            carried = {}

    new_body, removed = roadmap.prune_closed(body, set(closed) | roadmap.carried_numbers(carried),
                                             keep_carried=bool(carried))
    if carried:
        new_body = roadmap.rewrite_carried(new_body, carried)

    if waits_on_you is None:
        try:
            waits_on_you = roadmap.waiting_on_maintainer()
        except GardenError as problem:
            if say:
                say("Your next actions weren't checked for tickets that are Claude's to build: %s" % problem)
            waits_on_you = False
    if waits_on_you is not False:
        new_body, moved = roadmap.move_bare_tickets(new_body, *waits_on_you)
        if moved and say:
            for number in sorted(set(moved)):
                say("#%d moved to Claude's queue: no pull request, no open question" % number)

    if write and (removed or new_body != body):
        roadmap.set_issue_body(issue, roadmap.stamp_updated(new_body, roadmap.now_on_the_roadmap()))
    return new_body, removed


def strike(issue, body, closed=None, write=True):
    """(the roadmap with every closed ticket and PR struck through, the numbers struck). closed: the numbers to treat
    as closed (default: GitHub's). Writes it to the issue when write and something was struck."""
    if closed is None:
        closed = roadmap.closed_numbers()
    new_body, struck = roadmap.strike_closed(body, closed)

    if write and struck:
        roadmap.set_issue_body(issue, new_body)
    return new_body, struck


def strike_pull_request_dependencies(closed=None, pull_requests=None, write=True):
    """Strike what's closed in every open pull request's dependency lines (#422), so a stacked PR shows at a glance
    whether what it waits on is in. Returns [(pull request, [numbers struck])]; with write, each changed description
    is saved."""
    if closed is None:
        closed = roadmap.closed_numbers()
    if pull_requests is None:
        pull_requests = roadmap.open_pull_requests()

    changes = []
    for pull_request in pull_requests:
        new_body, struck = roadmap.strike_dependencies(pull_request["body"], closed)
        if not struck:
            continue
        if write:
            roadmap.set_pull_request_body(pull_request["number"], new_body)
        changes.append((pull_request["number"], struck))
    return changes


def waiting(issue, body, tickets=None, write=True):
    """Keep "Waiting on you" to exactly the tickets that wait on @hesco (#365).

    tickets: [{number, title, body, labels, assignees}] (default: GitHub's open tickets). Returns {"new_body",
    "added", "removed", "assign", "unassign", "both_labels", "changed", "waiting"}; waiting lists each ticket that
    waits, newest first: {"number", "open", "title"}. With write, the roadmap and the assignments are
    changed on GitHub; "Last updated" is set only when the list changed."""
    if tickets is None:
        tickets = roadmap.open_tickets()
    planned = roadmap.plan_waiting(tickets)
    new_body, added, removed = roadmap.rewrite_waiting(body, planned["waiting"])

    changed = new_body != body
    if changed:
        new_body = roadmap.stamp_updated(new_body, roadmap.now_on_the_roadmap())

    if write:
        if changed:
            roadmap.set_issue_body(issue, new_body)
        for number in planned["assign"]:
            roadmap.assign(number)
        for number in planned["unassign"]:
            roadmap.unassign(number)

    titles = {ticket["number"]: ticket.get("title") or "" for ticket in tickets}
    listed = [{"number": number, "open": planned["waiting"][number], "title": titles.get(number, "")}
              for number in sorted(planned["waiting"], reverse=True)]

    return {"new_body": new_body, "added": added, "removed": removed, "assign": planned["assign"],
            "unassign": planned["unassign"], "both_labels": planned["both_labels"], "changed": changed,
            "waiting": listed}


def archive(issue, body, heading, to=None, title=None, placeholder=None, write=True):
    """Move a finished section of the roadmap to an audit ticket (or, with `to`, a comment on that ticket). Returns
    what it did: {"title", "lines", "archived_to", "new_body"}. Without write, nothing is changed on GitHub and the new
    body names `to`, else `placeholder`, as the ticket it would go to."""
    on_date = roadmap.today()
    section_title = roadmap.section_title(body, heading)
    section = roadmap.section_text(body, heading)
    moved = {"title": section_title, "lines": section.count("\n") + 1, "archived_to": to or placeholder}

    if write:
        if to:
            roadmap.add_comment(to, "**%s**, archived from #%d on %s:\n\n%s" % (section_title, issue, on_date, section))
        else:
            ticket_title = title or "Audit archive: %s (%s)" % (section_title, on_date)
            body_of_ticket = roadmap.archive_ticket_body(section_title, section, on_date, issue)
            moved["archived_to"] = roadmap.new_archive_ticket(ticket_title, body_of_ticket)

    moved["new_body"] = roadmap.archive_section(body, heading, moved["archived_to"], on_date)
    if write:
        roadmap.set_issue_body(issue, moved["new_body"])
    return moved


def print_prune(out, issue, new_body, removed, as_body=False, dry_run=False, changed=None):
    """What prune did, for the command line: the new body itself with --body, else one line."""
    if as_body and not dry_run:
        out.raw(new_body)
        return OK
    if not removed and changed:
        out.info("%s #%d's lists of what master is waiting for." % ("Would rebuild" if dry_run else "Rebuilt", issue))
        return OK
    if not removed:
        out.info("Nothing to remove from #%d's lists: everything in them is still open." % issue)
        return NOTHING
    out.info("%s from #%d's lists: %s" % ("Would remove" if dry_run else "Removed", issue,
                                          ", ".join("#%d" % number for number in removed)))
    return OK


def print_strike(out, issue, new_body, struck, as_body=False, dry_run=False):
    """What strike did, for the command line: the new body itself with --body, else one line."""
    if as_body:
        out.raw(new_body)
        return OK
    if not struck:
        out.info("Nothing to strike on #%d: every closed ticket and PR it mentions is struck already." % issue)
        return NOTHING
    out.info("%s on #%d: %s" % ("Would strike" if dry_run else "Struck", issue,
                                 ", ".join("#%d" % number for number in struck)))
    return OK


def print_waiting(out, issue, result, as_body=False, dry_run=False):
    """What waits on @hesco, a line per ticket with its open questions, then what changed on #81 (with --body and
    no --dry-run: the new body itself)."""
    for number in result["both_labels"]:
        out.err("#%d carries both phone_client_android and phone_client_ios; it should carry one." % number)

    if as_body and not dry_run:
        out.raw(result["new_body"])
        return OK

    print_waiting_list(out, result["waiting"])

    changes = [("Added to Waiting on you", "Would add to Waiting on you", result["added"]),
               ("Taken off Waiting on you", "Would take off Waiting on you", result["removed"]),
               ("Assigned @hesco", "Would assign @hesco", result["assign"]),
               ("Unassigned @hesco", "Would unassign @hesco", result["unassign"])]
    said = False
    for done, would, numbers in changes:
        if numbers:
            out.info("%s: %s" % (would if dry_run else done, ", ".join("#%d" % number for number in numbers)))
            said = True

    if not said:
        out.info("No change to #%d: its Waiting on you already lists exactly these." % issue)
        return NOTHING
    return OK


def print_waiting_list(out, waiting):
    """Waiting on you: N tickets, then one line each: number, open questions, title."""
    out.info("Waiting on you: %d ticket%s" % (len(waiting), "" if len(waiting) == 1 else "s"))
    question_width = max([len(question_ranges(ticket["open"])) for ticket in waiting] or [0])

    for ticket in waiting:
        questions = question_ranges(ticket["open"])
        title = ticket["title"]
        if len(title) > 70:
            title = title[:69] + "…"
        out.info("  #%-4d %-*s  %s" % (ticket["number"], question_width, questions, title))
    out.info("")


def question_ranges(questions):
    """["Q1", "Q2", "Q3", "Q5"] as "Q1-Q3, Q5": runs shortened, so the column stays narrow."""
    numbers = sorted(int(question[1:]) for question in questions)
    runs = []
    for number in numbers:
        if runs and number == runs[-1][1] + 1:
            runs[-1][1] = number
        else:
            runs.append([number, number])
    return ", ".join("Q%d" % first if first == last else "Q%d-Q%d" % (first, last) for first, last in runs)


def print_archive(out, issue, moved, as_body=False, dry_run=False, to=None):
    """What archive did, for the command line: the new body itself with --body, else one line."""
    if as_body:
        out.raw(moved["new_body"])
        return OK
    if dry_run:
        out.info("Would move \"%s\" (%d lines) from #%d to %s." % (moved["title"], moved["lines"], issue,
                 "#%d, as a comment" % to if to else "a new audit ticket, closed and labeled roadmap"))
        return OK
    out.info("Moved \"%s\" from #%d to #%d." % (moved["title"], issue, moved["archived_to"]))
    return OK


def _numbers(text):
    return {int(number) for number in (text or "").replace(" ", "").split(",") if number}


def _tickets_from(path):
    """--tickets FILE: the open tickets as JSON, [{"number", "body", "labels", "assignees"}], for working offline."""
    if not path:
        return []
    with open(path, encoding="utf-8") as tickets_file:
        return json.load(tickets_file)


def _read(path):
    with open(path, encoding="utf-8") as body_file:
        return body_file.read()
