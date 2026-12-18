"""`garden dev roadmap strike|archive`: keep the roadmap (#81) current (#235).

    garden dev roadmap strike                      # strike through every closed ticket and PR the roadmap mentions
    garden dev roadmap strike --dry-run            # say what would be struck; change nothing
    garden dev roadmap archive "Ticket audit"      # move a finished audit to a new, closed audit ticket
    garden dev roadmap archive "Ticket audit" --to 142    # ... or into an existing ticket, as a comment

`strike` also runs by itself whenever a ticket or pull request closes (.github/workflows/roadmap.yml). `archive` is
for when an audit's responses are all in and @hesco says so: the section moves, whole, to the audit ticket (labeled
`roadmap`), and the roadmap keeps one line pointing to it. Through `gh` when it's signed in, else GITHUB_TOKEN.
`--body FILE` works on a saved copy instead of #81, offline (with `--closed N,N` for strike), and prints the result.
"""
import argparse

from . import roadmap
from .cli import NOTHING, OK

TARGET, NAME, HELP = "dev", "roadmap", "keep the roadmap current: strike through what's closed, archive finished audits"
FORMATTER = argparse.RawDescriptionHelpFormatter


def add_arguments(parser):
    parser.add_argument("--issue", type=int, default=roadmap.ROADMAP, metavar="N",
                        help="the roadmap's issue number (default %d)" % roadmap.ROADMAP)
    parser.add_argument("--body", metavar="FILE", help="work on this saved copy instead, offline; print the result")
    actions = parser.add_subparsers(dest="action", metavar="ACTION", required=True)

    strike = actions.add_parser("strike", help="strike through every closed ticket and pull request it mentions")
    strike.add_argument("--closed", metavar="N,N", help="with --body: the numbers to treat as closed")

    archive = actions.add_parser("archive", help="move a finished audit's section to an audit ticket")
    archive.add_argument("heading", help="the section's heading (its start will do)")
    archive.add_argument("--to", type=int, metavar="N", help="add it to ticket N as a comment, not a new ticket")
    archive.add_argument("--title", help="the new ticket's title (default: \"Audit archive: HEADING (DATE)\")")
    archive.add_argument("--number", type=int, default=0, metavar="N",
                         help="with --body: the archive ticket's number to point to (default: N, as a placeholder)")
    for action in (strike, archive):              # --dry-run after the action too, as everywhere else in garden
        action.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS,
                            help="say what would change; change nothing")


def run(a, out):
    body = _read(a.body) if a.body else roadmap.issue_body(a.issue)
    if a.action == "strike":
        closed = _numbers(a.closed) if a.body else None
        new_body, struck = strike(a.issue, body, closed, write=not (a.body or a.dry_run))
        return print_strike(out, a.issue, new_body, struck, as_body=bool(a.body), dry_run=a.dry_run)

    moved = archive(a.issue, body, a.heading, to=a.to, title=a.title, placeholder=a.number,
                    write=not (a.body or a.dry_run))
    return print_archive(out, a.issue, moved, as_body=bool(a.body), dry_run=a.dry_run, to=a.to)


def strike(issue, body, closed=None, write=True):
    """(the roadmap with every closed ticket and PR struck through, the numbers struck). closed: the numbers to treat
    as closed (default: GitHub's). Writes it to the issue when write and something was struck."""
    if closed is None:
        closed = roadmap.closed_numbers()
    new_body, struck = roadmap.strike_closed(body, closed)

    if write and struck:
        roadmap.set_issue_body(issue, new_body)
    return new_body, struck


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


def _read(path):
    with open(path, encoding="utf-8") as body_file:
        return body_file.read()
