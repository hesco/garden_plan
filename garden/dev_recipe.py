"""`garden dev recipe N CHECKS.md [--reproduce STEPS.md]`: put the "How to test this PR" section into pull request N
(#176, ported from scripts/pr-test-recipe).

PRs opened through the API skip .github/pull_request_template.md, as API issues skip the issue forms. This puts the
template's how-to-test section into the PR's description, with this PR's number and its own parts filled in: CHECKS.md,
the checks (commands, each followed by the output to expect; .claude/CLAUDE.md, "Pull requests"), and STEPS.md, the issue's
steps to reproduce on master, as step 0 (left out without it). It replaces an earlier recipe between the how-to-test
markers, or goes before the "Generated with" footer. Through `gh` when it's signed in, else GITHUB_TOKEN (#178).
"""
import os
import re

from . import github, paths
from .cli import OK

TARGET, NAME, HELP = "dev", "recipe", "put the \"How to test this PR\" section into a pull request's description"
START, END = "<!-- how-to-test: start -->", "<!-- how-to-test: end -->"
# Step 2's placeholder runs to step 3, whatever step 3 is called (#412 renamed it).
CHECK_PLACEHOLDER = re.compile(r"\*\*2\. Check\*\*\n.*?(?=\n\*\*3\. )", re.S)
REPRODUCE_PLACEHOLDER = re.compile(r"\*\*0\. How to reproduce the issue\*\*.*?(?=\*\*1\. Set up)", re.S)
CLIENT_BRANCHES = ("master", "cli_client", "desktop_client", "phone_client", "add_seed")
OWN_BRANCH = re.compile(r"\bgit\s+(?:checkout\s+-[bB]|switch\s+-[cC])\s+(\S+)")
BACK_TO_CLIENT = re.compile(r"\bgit\s+(?:checkout|switch)\s+(%s)\b\s*$" % "|".join(CLIENT_BRANCHES))
# a git command at the start of a line or after && ; || (not "git merge" inside a printf's text)
CHANGES_A_BRANCH = re.compile(r"(?:^|&&|;|\|\|)\s*git\s+(?:merge(?!\s+--abort)|rebase(?!\s+--abort)|reset\s+--hard|push|"
                              r"pull\s+[^\n]*--rebase|cherry-pick|commit)(?![-\w])")


def add_arguments(parser):
    parser.add_argument("pr", type=int, metavar="N", help="the pull request's number")
    parser.add_argument("checks", metavar="CHECKS.md", help="the checks: commands, each with the output to expect")
    parser.add_argument("--reproduce", metavar="STEPS.md", help="step 0: the issue's steps to reproduce, on master")
    parser.add_argument("--empty", action="store_true", help="the checks start from a new, empty garden")
    parser.add_argument("--note", default="", help="one more sentence after the set-up")
    parser.add_argument("--no-docs-review", action="store_true",
                        help="leave out the steps to inspect the PR's changes to docs/ by hand (#326)")


def template_section(code_root=None):
    """The template's how-to-test section, markers included."""
    template = os.path.join(code_root or paths.code_root(), ".github", "pull_request_template.md")
    with open(template, encoding="utf-8") as template_file:
        text = template_file.read()
    return text[text.index(START):text.index(END) + len(END)]


DOCS_REVIEW = """**By hand: what this PR changes in `docs/`, and that nothing written there gets lost**

From `../code`, the PR's checkout. `origin/{base}...HEAD`, with three dots, compares from where the PR began on
`{base}`, the branch it merges into, so later work there doesn't show up as removed. Fetch it first:

```
git fetch origin {base}
```

The pages it changes:

```
git diff --stat origin/{base}...HEAD -- docs/
```

Expect these pages, each with its count of lines changed:

{pages}

Every line it takes out. Each should come back reworded, or moved, in the lines it puts in:

```
git diff origin/{base}...HEAD -- docs/ \\
    | grep '^-[^-]'
```

Every line it puts in:

```
git diff origin/{base}...HEAD -- docs/ \\
    | grep '^+[^+]'
```

The whole diff, with its context, as a reviewer reads it:

```
git diff origin/{base}...HEAD -- docs/
```

The generated Usage pages still match their templates: rebuilding them writes nothing, and git sees no change.

```
garden docs rebuild
```

```
git status --short docs/
```

Expect: `0 page(s) written`, and no output from `git status`.
"""


def docs_review(changed_paths, base="master"):
    """The by-hand steps to inspect a PR's changes to docs/ (@hesco, 2026-12-18: #326), or "" when it changes none.
    They compare with the branch the PR merges into: cli_client or desktop_client, before master (@hesco,
    2026-12-18)."""
    doc_pages = sorted(path for path in changed_paths if path.startswith("docs/"))
    if not doc_pages:
        return ""

    pages = "<br>\n".join("> `%s`" % page for page in doc_pages) + "<br>"
    return DOCS_REVIEW.format(pages=pages, base=base)


def recipe_section(pr, checks, empty=False, note="", reproduce=None, code_root=None, changed_paths=(), base="master"):
    """The template's section with this PR's number, garden kind, note, steps to reproduce and checks filled in."""
    section = template_section(code_root).replace("NN", str(pr))

    # the try line, alone in its block: what it does is in the text above the block, never a comment in it (#447)
    try_line = "garden dev try %d%s" % (pr, " --empty" if empty else "")
    section = re.sub(r"^(# [^\n]*\n)?garden dev try %d( .*)?$" % pr, lambda match: try_line, section, count=1, flags=re.M)
    section = section.replace(" (add `--empty` for a new, empty garden instead of the 2027 fixture):", ":", 1)

    garden_kind = "a new, empty garden (`garden init`)" if empty else "the 2027 fixture garden (your workbook's plan)"
    section = section.replace("You start in the try garden.", "You start in the try garden, %s." % garden_kind)
    if note:
        section = section.replace("are not touched.", "are not touched. %s" % note, 1)

    step_zero = ""
    if reproduce:
        step_zero = ("**0. How to reproduce the issue** (in your own shell, on master, without this PR):\n\n"
                     + reproduce.strip() + "\n\n")
    section = REPRODUCE_PLACEHOLDER.sub(lambda match: step_zero, section)
    review = docs_review(changed_paths, base)
    all_checks = checks.strip() + ("\n\n" + review.strip() if review else "")
    return CHECK_PLACEHOLDER.sub(lambda match: "**2. Check**\n\n" + all_checks + "\n", section)


def with_section(body, section):
    """The PR body with the section replaced, or inserted before the footer (or at the end)."""
    if START in body:
        return re.sub(re.escape(START) + ".*?" + re.escape(END), lambda match: section, body, flags=re.S)
    footer = re.search(r"\n(🤖 Generated with|---\n_Generated by)", body)
    if not footer:
        return body.rstrip() + "\n\n" + section + "\n"
    return body[:footer.start()].rstrip() + "\n\n" + section + "\n\n" + body[footer.start():].lstrip("\n")


def commands_in(markdown):
    """(line number, command) for each line inside the markdown's code blocks."""
    commands = []
    in_block = False
    for number, line in enumerate(markdown.splitlines(), start=1):
        if line.strip().startswith("```"):
            in_block = not in_block
            continue
        if in_block and line.strip():
            commands.append((number, line.strip()))
    return commands


def client_branch_hazards(*markdowns):
    """The commands that would merge, rebase, reset, commit or push while on a client branch (#447).

    A recipe starts on a client branch, or on whatever @hesco has checked out; such a step is safe only after the
    recipe has made a branch of its own (git checkout -b / git switch -c), and until it goes back to a client branch."""
    hazards = []
    for markdown in markdowns:
        on_own_branch = False
        for number, command in commands_in(markdown or ""):
            if OWN_BRANCH.search(command):
                on_own_branch = True
            elif BACK_TO_CLIENT.search(command):
                on_own_branch = False
            elif CHANGES_A_BRANCH.search(command) and not on_own_branch:
                hazards.append((number, command))
    return hazards


def read_text(path):
    with open(path, encoding="utf-8") as text_file:
        return text_file.read()


def client_branch_warnings(checks, reproduce):
    """The warnings for steps that would change a client branch in @hesco's checkout; the recipe is still written."""
    return ["WARN line %d: `%s` would change the branch you're on, perhaps a client branch (%s). Make a branch of its "
            "own first (git checkout -b NAME-throw-me-away) and delete it at the end (docs/dev/recovery.md)."
            % (number, command, ", ".join(CLIENT_BRANCHES))
            for number, command in client_branch_hazards(reproduce, checks)]


OPENS_A_TRY = re.compile(r"^garden dev try \d+\b")
LEAVES_A_TRY = re.compile(r"^(exit|garden dev try --clean)\b")


def template_repeat_warnings(checks):
    """The warnings for checks that repeat what the template does (#535; @hesco, in chat, 2026-12-23 21:46, 21:59):
    Set up opens the try shell, and step 3, after the docs review, leaves and cleans up."""
    warnings = []
    for number, command in commands_in(checks):
        if OPENS_A_TRY.search(command):
            warnings.append("WARN line %d: `%s` repeats Set up, which already opens the try shell: the checks start "
                            "inside it." % (number, command))
        elif LEAVES_A_TRY.search(command):
            warnings.append("WARN line %d: `%s` repeats the template's step 3, which leaves and cleans up after the "
                            "docs review: put what must happen before leaving (stopping a server) as the last check."
                            % (number, command))
    return warnings


def run(a, out):
    reproduce = read_text(a.reproduce) if a.reproduce else None
    checks = read_text(a.checks)
    for warning in client_branch_warnings(checks, reproduce) + template_repeat_warnings(checks):
        out.info(warning)
    changed_paths = [] if a.no_docs_review else github.pull_request_files(a.pr)
    base = github.pull_request_base(a.pr)
    section = recipe_section(a.pr, checks, a.empty, a.note, reproduce, changed_paths=changed_paths, base=base)
    new_body = with_section(github.pull_request_body(a.pr).rstrip("\n"), section)
    if a.dry_run:
        out.info(new_body)
        return OK
    github.set_pull_request_body(a.pr, new_body)
    out.info("Updated the test recipe of PR %d." % a.pr)
    return OK
