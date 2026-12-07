#!/usr/bin/env python3
"""seed_ingest.py is replaced by `garden seed` (#46). This wrapper stays for a release or two.

  seed_ingest.py fetch URL [URL ...] [--out DIR] [--sleep 5] [--render]     same as: garden seed fetch ...
  seed_ingest.py fetch --html saved_page.html --url URL                      same as: garden seed fetch --html ... --url ...

apply, add, fill and rename used to edit the workbook in place. Seeds now go into the database, and the workbook is
built from it, so those use garden instead:

  garden seed apply RECORD.json [...] [--name N] [--base B] [--update]     vendor, dated prices, variety
  garden seed add URL [...]                                                 fetch + apply in one step
  garden seed fill [--variety NAME] [--crop CROP] [--all-rows]              blanks from the crop's generic profile
  garden seed rename "old name" "new name"                                  everywhere the variety is used
  garden sheet build                                                        then rebuild the workbook

fetch writes records to DATA/local/seed_ingest/ (DATA as garden finds it: $GARDEN_HOME, the nearest garden.toml, else
this repository's data/). Folders named seed_ingest that older versions wrote next to the scripts or where you ran
them are moved there on the next fetch (a file already there is never overwritten).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPLACED = ("apply", "add", "fill", "rename")


def import_garden():
    try:
        import garden                                       # noqa: F401  (installed: pip install -e .)
    except ImportError:
        sys.path.insert(0, os.path.dirname(HERE))           # a checkout run without installing
    from garden import seed
    return seed


def data_root():
    """The garden's data folder: $GARDEN_HOME, else the nearest garden.toml (its [paths] data), else this repository's data/."""
    if os.environ.get("GARDEN_HOME"):
        return os.path.abspath(os.environ["GARDEN_HOME"])
    folder = os.getcwd()
    while True:
        toml = os.path.join(folder, "garden.toml")
        if os.path.isfile(toml):
            relative = "data"
            try:
                try:
                    import tomllib
                except ImportError:
                    import tomli as tomllib
                with open(toml, "rb") as toml_file:
                    relative = tomllib.load(toml_file).get("paths", {}).get("data") or "data"
            except Exception:
                pass
            return os.path.normpath(os.path.join(folder, os.path.expanduser(relative)))
        if os.path.dirname(folder) == folder:
            break
        folder = os.path.dirname(folder)
    return os.path.normpath(os.path.join(HERE, "..", "data"))


def move_old_record_folders(destination):
    """Older versions wrote ./seed_ingest beside the scripts or where they were run: move those files over."""
    candidates = []
    for folder in (os.path.join(HERE, "..", "seed_ingest"), os.path.join(HERE, "seed_ingest"),
                   os.path.join(os.getcwd(), "seed_ingest")):
        folder = os.path.normpath(folder)
        if folder != destination and os.path.isdir(folder) and folder not in candidates:
            candidates.append(folder)

    for old_folder in candidates:
        files = [name for name in os.listdir(old_folder) if os.path.isfile(os.path.join(old_folder, name))]
        if not files:
            continue
        os.makedirs(destination, exist_ok=True)
        moved = kept = 0
        for name in files:
            if os.path.exists(os.path.join(destination, name)):
                kept += 1
                continue
            os.replace(os.path.join(old_folder, name), os.path.join(destination, name))
            moved += 1
        print("moved %d file(s) from %s to %s" % (moved, old_folder, destination)
              + ("; %d left there because %s already has a file of that name" % (kept, destination) if kept else ""))
        try:
            os.rmdir(old_folder)
        except OSError:
            pass


def fetch(arguments):
    seed = import_garden()
    urls, out_folder, pause, saved_page, saved_url, use_browser = [], None, 5.0, None, None, False
    index = 0
    while index < len(arguments):
        argument = arguments[index]
        if argument == "--out":
            out_folder, index = arguments[index + 1], index + 2
        elif argument == "--sleep":
            pause, index = float(arguments[index + 1]), index + 2
        elif argument == "--html":
            saved_page, index = arguments[index + 1], index + 2
        elif argument == "--url":
            saved_url, index = arguments[index + 1], index + 2
        elif argument == "--render":
            use_browser, index = True, index + 1
        else:
            urls.append(argument)
            index += 1

    if out_folder is None:
        out_folder = os.path.join(data_root(), "local", "seed_ingest")
        move_old_record_folders(out_folder)
    print("seed_ingest.py is replaced by `garden seed fetch` (same options).")
    return seed.fetch_records(urls, out_folder, pause, saved_page=saved_page, saved_page_url=saved_url,
                              use_browser=use_browser, with_images=False)     # as before; garden seed fetch keeps photos


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("fetch",) + REPLACED:
        sys.exit(__doc__)
    if sys.argv[1] in REPLACED:
        sys.exit("seed_ingest.py %s edited the workbook. Seeds now go into the database; use `garden seed %s` "
                 "(see `garden seed %s --help`), then `garden sheet build`." % ((sys.argv[1],) * 3))
    fetch(sys.argv[2:])


if __name__ == "__main__":
    main()
