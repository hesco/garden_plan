"""The one-time rename of the acceptance tests to four-digit ticket numbers (#199), kept so it can be read and re-run:
`python3 tests/pad_acceptance_names.py` from a checkout that still has unpadded names.

    tests/acceptance/1_text_store.t     -> tests/acceptance/0001_text_store.t
    tests/acceptance/111_shop_order.t   -> tests/acceptance/0111_shop_order.t
    tests/acceptance/site_reanchor.t    -> tests/acceptance/0214_site_reanchor.t   (its ticket, made for it: #214)

So `ls` and `prove` list them in ticket order. Each file moves with `git mv` (`git log --follow` keeps its history),
then every tracked text file that names one is rewritten, except the project's history (the development history and
its design records), which says what was true then. The naming rule, `NN_<topic>.t`, becomes `NNNN_<topic>.t`.
Run it again after a branch adds an unpadded test: it renames only what's left.
"""
import os
import re
import subprocess

FOLDER = "tests/acceptance"
UNNUMBERED = {"site_reanchor.t": 214}               # a test that had no ticket of its own until #214
HISTORY = ("docs/dev/development_history.md", "docs/dev/issues/")
TEXT_SUFFIXES = (".md", ".in", ".py", ".t", ".sh", ".yml", ".toml", ".txt", "Dockerfile", "Jenkinsfile",
                 "Jenkinsfile.build_garden_packages")
SKIP = ("data/", "tests/fixtures/", "seed_ingest_example/", "tests/pad_acceptance_names.py",
        "tests/docs_layout_move.py")
NUMBERED = re.compile(r"^(\d{1,3})_([a-z0-9_]+)\.t$")
RULES = [                                            # the naming rule, wherever it's written down
    (re.compile(r"(?<![\w<])NN_<topic>\.t"), "NNNN_<topic>.t"),
]


def git(*words):
    return subprocess.run(("git",) + words, check=True, capture_output=True, text=True).stdout


def padded(name):
    """The four-digit name for a test file's name, or None when it's already padded or isn't a ticket's test."""
    if name in UNNUMBERED:
        return "%04d_%s" % (UNNUMBERED[name], name)
    match = NUMBERED.match(name)
    if match and len(match.group(1)) < 4:
        return "%04d_%s.t" % (int(match.group(1)), match.group(2))
    return None


def main():
    renames = {}
    for name in sorted(os.listdir(FOLDER)):
        new = padded(name)
        if new:
            git("mv", os.path.join(FOLDER, name), os.path.join(FOLDER, new))
            renames[name] = new

    names = sorted(renames, key=len, reverse=True)
    mention = re.compile(r"(?<![\w-])(%s)(?![\w-])" % "|".join(re.escape(name[:-2]) + r"\\?\.t" for name in names)) \
        if names else None

    changed = []
    for path in git("ls-files").split("\n"):
        if not path or path.startswith(SKIP + HISTORY) or not path.endswith(TEXT_SUFFIXES):
            continue
        with open(path, encoding="utf-8") as source:
            text = source.read()
        new_text = text
        if mention:
            new_text = mention.sub(lambda match: renames[match.group(1).replace("\\.", ".")].replace(
                ".t", "\\.t") if "\\." in match.group(1) else renames[match.group(1)], new_text)
        for pattern, replacement in RULES:
            new_text = pattern.sub(replacement, new_text)
        if new_text != text:
            with open(path, "w", encoding="utf-8") as target:
                target.write(new_text)
            changed.append(path)
    print("renamed %d test(s); rewrote %d file(s)" % (len(renames), len(changed)))


if __name__ == "__main__":
    main()
