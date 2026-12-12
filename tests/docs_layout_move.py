"""The one-time move of garden's Markdown into its audience folders (#175, #184), kept so the move can be read and
re-run: `python3 tests/docs_layout_move.py` from a checkout that still has the old layout.

    the root          README.md only; CLAUDE.md and HANDOFF.md to .claude/; the rest to docs/
    docs/app/         using garden: install, getting started, the Usage pages and their templates, colors, feedback
    docs/ag_science/  the growing science: winter, soil temperature
    docs/dev/         developing garden: principles, architecture, design notes, the history and its records

Every file moves with `git mv`, so `git log --follow` keeps its history. Then every tracked text file is rewritten:
- a Markdown link is resolved from where its file was, and written again from where the file is now, so links from
  moved pages and to moved pages both keep working (a template's links count from the page it makes);
- a path named in text (`docs/winter.md`, `CLAUDE.md`, `docs/templates/`) becomes its new path, except in the
  project's history (development_history.md, the design records, HANDOFF.md), which says what was true then.
Code that builds these paths from parts (os.path.join(root, "docs", ...)) is changed by hand in the same PR.
"""
import os
import re
import subprocess
import sys

MOVES = {                                           # old path -> new path; a folder moves with what's in it
    "CLAUDE.md": ".claude/CLAUDE.md",
    "HANDOFF.md": ".claude/HANDOFF.md",
    "CONTRIBUTING.md": "docs/CONTRIBUTING.md",      # GitHub links contributing guidelines from the root, docs/ or .github/
    "Package.md": "docs/dev/Package.md",
    "Usage.md": "docs/app/Usage.md",
    "docs/templates": "docs/app/templates",
    "docs/install.md": "docs/app/install.md",
    "docs/getting_started.md": "docs/app/getting_started.md",
    "docs/colors.md": "docs/app/colors.md",
    "docs/feedback.md": "docs/app/feedback.md",
    "docs/funding.md": "docs/app/funding.md",
    "docs/winter.md": "docs/ag_science/winter.md",
    "docs/soil_temp.md": "docs/ag_science/soil_temp.md",
    "docs/principles.md": "docs/dev/principles.md",
    "docs/architecture.md": "docs/dev/architecture.md",
    "docs/development_history.md": "docs/dev/development_history.md",
    "docs/growing_spaces.md": "docs/dev/growing_spaces.md",
    "docs/growing_units.md": "docs/dev/growing_units.md",
    "docs/odfpy_workbook.md": "docs/dev/odfpy_workbook.md",
    "docs/issues": "docs/dev/issues",
}
USAGE_PAGES = re.compile(r"^docs/(Usage\.[\w.]+\.md)$")         # the generated per-command pages
HISTORY = ("docs/dev/development_history.md", "docs/dev/issues/", ".claude/HANDOFF.md")
TEXT_SUFFIXES = (".md", ".in", ".py", ".t", ".sh", ".yml", ".toml", ".txt", ".gitattributes", "Dockerfile",
                 "Jenkinsfile", "Jenkinsfile.build_garden_packages")
SKIP = ("data/", "tests/fixtures/", "seed_ingest_example/", "tests/docs_layout_move.py")
LINK = re.compile(r"(\]\()([^)\s#]+)((?:#[^)\s]*)?\))")


def git(*words):
    return subprocess.run(("git",) + words, check=True, capture_output=True, text=True).stdout


def moved(path):
    """Where a repository path is after the move (itself when it doesn't move)."""
    match = USAGE_PAGES.match(path)
    if match:
        return "docs/app/" + match.group(1)
    for old, new in MOVES.items():
        if path == old or path.startswith(old + "/"):
            return new + path[len(old):]
    return path


def page_of_template(path):
    """A Usage template's links count from the page it makes, before the move (Usage.md at the root, the others in
    docs/) and after (all in docs/app/); any other file's from itself."""
    name = os.path.basename(path)[:-len(".in")]
    if path.startswith("docs/app/templates/") and path.endswith(".md.in"):
        return "docs/app/" + name
    if path.startswith("docs/templates/") and path.endswith(".md.in"):
        return name if name == "Usage.md" else "docs/" + name
    return path


def old_location(new_path, back):
    """The path a file had before the move."""
    return back.get(new_path, new_path)


def rewrite_links(text, old_file, new_file):
    """Each relative link: from the file's old place to its target's new place, from the file's new place."""
    old_folder, new_folder = os.path.dirname(old_file), os.path.dirname(new_file)

    def again(match):
        target = match.group(2)
        if re.match(r"^[a-z]+:", target) or target.startswith("/"):
            return match.group(0)
        resolved = os.path.normpath(os.path.join(old_folder, target))
        if resolved.startswith(".."):
            return match.group(0)
        relative = os.path.relpath(moved(resolved), new_folder or ".").replace(os.sep, "/")
        if target.endswith("/") and not relative.endswith("/"):
            relative += "/"
        return match.group(1) + relative + match.group(3)

    return LINK.sub(again, text)


def mention_rules():
    """(pattern, replacement) for paths named in text: whole paths first, then folder prefixes."""
    rules = []
    for old, new in sorted(MOVES.items(), key=lambda pair: -len(pair[0])):
        boundary_end = r"(?=/|')" if "." not in os.path.basename(old) else r"(?![\w-]|\.\w)"
        rules.append((re.compile(r"(?<![\w./-])" + re.escape(old) + boundary_end), new))
    rules.append((re.compile(r"(?<![\w./-])docs/(Usage\.)"), r"docs/app/\1"))
    return rules


REPOSITORY_URL = re.compile(r"(https://github\.com/hesco/garden_plan/(?:blob|tree)/master/)([\w./-]+?)(?=[)#\s>`\"']|$)",
                            re.M)


def rewrite_repository_urls(text):
    """Links to a file on GitHub (".../blob/master/docs/install.md") follow the file too."""
    return REPOSITORY_URL.sub(lambda match: match.group(1) + moved(match.group(2).rstrip("/"))
                              + ("/" if match.group(2).endswith("/") else ""), text)


def shell_path_rules():
    """In the tests' shell, paths under a variable ("$code/docs/winter.md", "$copy"/Usage.md): the same moves."""
    rules = []
    for old, new in sorted(MOVES.items(), key=lambda pair: -len(pair[0])):
        boundary_end = r"(?=/)" if "." not in os.path.basename(old) else r"(?![\w-]|\.\w)"
        rules.append((re.compile(r'(\$\w+"?/)' + re.escape(old) + boundary_end), r"\g<1>" + new))
    rules.append((re.compile(r'(\$\w+"?/)docs/(Usage\.)'), r"\g<1>docs/app/\2"))
    return rules


def rewrite_mentions(text, rules, markdown):
    """Paths named in text; in Markdown, not the link targets, which rewrite_links has already made relative."""
    def plain(part):
        for pattern, replacement in rules:
            part = pattern.sub(replacement, part)
        return part

    if not markdown:
        return plain(text)
    pieces, last = [], 0
    for match in LINK.finditer(text):
        pieces.append(plain(text[last:match.start(2)]))
        pieces.append(text[match.start(2):match.end(2)])
        last = match.end(2)
    pieces.append(plain(text[last:]))
    return "".join(pieces)


def main():
    if not os.path.exists("CLAUDE.md"):
        sys.exit("already moved (no CLAUDE.md at the root)")
    tracked = git("ls-files").split("\n")
    moves = sorted({(path, moved(path)) for path in tracked if path and moved(path) != path})
    for folder in sorted({os.path.dirname(new) for _, new in moves}):
        os.makedirs(folder, exist_ok=True)
    for old, new in moves:
        git("mv", old, new)
    back = {new: old for old, new in moves}

    rules = mention_rules()
    for path in git("ls-files").split("\n"):
        if not path or path.startswith(SKIP) or not path.endswith(TEXT_SUFFIXES):
            continue
        with open(path, encoding="utf-8") as source:
            text = source.read()
        original = text
        if path.endswith((".md", ".md.in")):
            text = rewrite_links(text, page_of_template(old_location(path, back)), page_of_template(path))
        if not path.startswith(HISTORY):
            text = rewrite_mentions(text, rules, path.endswith((".md", ".md.in")))
        if not path.startswith(HISTORY):
            text = rewrite_repository_urls(text)
        if path.endswith((".t", ".sh")):
            text = rewrite_mentions(text, shell_path_rules(), False)
        if text != original:
            with open(path, "w", encoding="utf-8") as target:
                target.write(text)
    print("moved %d files" % len(moves))


if __name__ == "__main__":
    main()
