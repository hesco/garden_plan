"""`garden images fetch [--only TEXT] [--sleep SECONDS] [--folder DIR]`: download again the photos you picked.

Photos are picked one at a time with `garden images add` (garden does not search image sites, rule 7; see #77). This
downloads any photo that credits.json records but that is missing from DATA/local/photos (a fresh clone, say), and
lists the enabled varieties' photos that have no source yet. Needs internet; honours each site's robots.txt."""
import os

from . import db, images
from .cli import OK, PROBLEMS

TARGET, NAME, HELP = "images", "fetch", "download again the photos you picked that are missing (garden images add)"


def add_arguments(parser):
    parser.add_argument("--only", metavar="TEXT", help="only varieties whose name contains TEXT")
    parser.add_argument("--sleep", type=float, default=2.0, metavar="SECONDS",
                        help="pause before each request (default 2)")
    parser.add_argument("--folder", metavar="DIR", help="where the photos go (default DATA/local/photos)")


def run(a, out):
    root = db.data_dir(a.data_dir)
    folder = os.path.abspath(a.folder) if a.folder else images.photo_folder(root)
    connection = db.connect(root, readonly=True)
    try:
        if a.dry_run:
            varieties = images.enabled_varieties(connection, a.only)
            out.info("Would check the photos of %d variet%s in %s." % (len(varieties), "y" if len(varieties) == 1
                                                                        else "ies", folder))
            return OK
        result = images.fetch_photos(connection, folder, only=a.only, pause_seconds=a.sleep, say=out.info)
    finally:
        connection.close()

    out.info("%d of %d photos present in %s (%d downloaded again)." % (result["present"], result["wanted"], folder,
                                                                      len(result["fetched"])))
    if result["without_source"]:
        out.info("%d have no photo yet. Pick one on commons.wikimedia.org (open licence) and add it:"
                 % len(result["without_source"]))
        out.info('  garden images add "VARIETY" seedling|plant|edible https://commons.wikimedia.org/wiki/File:...')
        for key in result["without_source"]:
            out.detail("  " + key)
    out.info("Next: `garden report build` uses them.")
    return PROBLEMS if result["failed"] else OK
