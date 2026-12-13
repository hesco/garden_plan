"""`garden dev roadmap strike|archive`: keep the roadmap (#81) current (#235).

    garden dev roadmap strike                      # strike through every closed ticket and PR the roadmap mentions
    garden dev roadmap strike --dry-run            # say what would be struck; change nothing
    garden dev roadmap archive "Ticket audit"      # move a finished audit to a new, closed audit ticket
    garden dev roadmap archive "Ticket audit" --to 142    # ... or into an existing ticket, as a comment

`strike` also runs by itself whenever a ticket or pull request closes (.github/workflows/roadmap.yml). `archive` is
for when an audit's responses are all in and @hesco says so: the section moves, whole, to the audit ticket (labelled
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
        return strike(a, out, body)
    return archive(a, out, body)


def strike(a, out, body):
    closed = _numbers(a.closed) if a.body else roadmap.closed_numbers()
    new_body, struck = roadmap.strike_closed(body, closed)

    if a.body:
        print(new_body, end="")
        return OK
    if not struck:
        out.info("Nothing to strike on #%d: every closed ticket and PR it mentions is struck already." % a.issue)
        return NOTHING
    out.info("%s on #%d: %s" % ("Would strike" if a.dry_run else "Struck", a.issue,
                                 ", ".join("#%d" % number for number in struck)))
    if not a.dry_run:
        roadmap.set_issue_body(a.issue, new_body)
    return OK


def archive(a, out, body):
    on_date = roadmap.today()
    title = roadmap.section_title(body, a.heading)
    section = roadmap.section_text(body, a.heading)

    if a.body:
        print(roadmap.archive_section(body, a.heading, a.to or a.number, on_date), end="")
        return OK
    if a.dry_run:
        out.info("Would move \"%s\" (%d lines) from #%d to %s." % (title, section.count("\n") + 1, a.issue,
                 "#%d, as a comment" % a.to if a.to else "a new audit ticket, closed and labelled roadmap"))
        return OK

    if a.to:
        roadmap.add_comment(a.to, "**%s**, archived from #%d on %s:\n\n%s" % (title, a.issue, on_date, section))
        archived_to = a.to
    else:
        ticket_title = a.title or "Audit archive: %s (%s)" % (title, on_date)
        archived_to = roadmap.new_archive_ticket(ticket_title, roadmap.archive_ticket_body(title, section, on_date,
                                                                                           a.issue))
    roadmap.set_issue_body(a.issue, roadmap.archive_section(body, a.heading, archived_to, on_date))
    out.info("Moved \"%s\" from #%d to #%d." % (title, a.issue, archived_to))
    return OK


def _numbers(text):
    return {int(number) for number in (text or "").replace(" ", "").split(",") if number}


def _read(path):
    with open(path, encoding="utf-8") as body_file:
        return body_file.read()
