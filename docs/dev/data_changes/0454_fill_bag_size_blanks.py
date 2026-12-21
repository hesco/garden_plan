"""#454: four varieties that filled their blanks from each other get them from their crop's generic row instead.

    python3 docs/dev/data_changes/0454_fill_bag_size_blanks.py   # from the repository's root

Green 'Joi Choi' and Green 'Vit' filled their blanks from each other, as did Pea 'Oregon Giant' and Pea 'Sugar Daddy
Snap', so none of the four has a bag size, root depth or plants per bag. Each now fills its blanks from the generic row
of its own crop, as `garden seed fill` does: values it has are kept, filled ones are marked estimated (rule 8).
Running it again changes nothing.
"""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

from garden import seed  # noqa: E402

BASES = [
    ("Green 'Joi Choi'", "Bok choy (variety TBD)"),
    ("Green 'Vit'", "Corn salad / mache (variety TBD)"),
    ("Pea 'Oregon Giant'", "Peas, English (variety TBD)"),
    ("Pea 'Sugar Daddy Snap'", "Peas, English (variety TBD)"),
]


def fill_from_bases(connection):
    """Each variety's blanks from its base row; [(variety, [filled columns])] for those that changed."""
    varieties = seed.read_varieties(connection)
    changed = []
    with connection:
        for variety, base in BASES:
            profile = seed.Profile("row", base, varieties[base])
            filled, _still_blank = seed.fill_one(connection, varieties[variety], profile)
            if filled:
                changed.append((variety, filled))
    return changed


def run(command, data):
    subprocess.run([sys.executable, "-m", "garden", "--data-dir", data] + command, check=True, cwd=ROOT)


def main():
    work = tempfile.mkdtemp(prefix="garden-0454-")
    data = os.path.join(work, "data")
    shutil.copytree(os.path.join(ROOT, "data"), data, ignore=shutil.ignore_patterns("local"))
    run(["data", "load"], data)

    connection = sqlite3.connect(os.path.join(data, "local", "garden.sqlite"))
    changed = fill_from_bases(connection)
    connection.close()

    if changed:
        run(["data", "dump"], data)
        shutil.rmtree(os.path.join(ROOT, "data", "crops"))
        shutil.copytree(os.path.join(data, "crops"), os.path.join(ROOT, "data", "crops"))
        shutil.copy(os.path.join(data, "manifest.json"), os.path.join(ROOT, "data", "manifest.json"))
    shutil.rmtree(work)

    for variety, filled in changed:
        print("%s: filled %s" % (variety, ", ".join(filled)))
    print("filled %d varieties%s" % (len(changed), "" if changed else ": nothing new"))


if __name__ == "__main__":
    main()

# 0454_fill_bag_size_blanks.py: four varieties' blanks from their own crop's generic row.
#
# BASES
#   Each variety and the generic row it fills from. 'Vit' is a mâche (corn salad); 'Joi Choi' a bok choy; both peas
#   take English peas' row, the nearest generic pea garden has.
# fill_from_bases
#   seed.fill_one, with the base given rather than guessed: guessing by the name's first word is what paired them.
# main
#   A scratch copy of data/, the blanks filled there, crops/ copied back.
