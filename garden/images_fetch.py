"""`garden images fetch [--only TEXT] [--sleep SECONDS] [--folder DIR]`: identification photos from Wikimedia Commons.

Three photos (young plant, mature plant, edible part) for every variety with a planting enabled, open licences only,
with credits, into DATA/local/photos (the report finds them there). Only missing photos are searched for; delete a
wrong one and run again for the next candidate. Look at the results: an image search can return the wrong species.
Needs internet."""
import os

from . import db, images
from .cli import OK, PROBLEMS

TARGET, NAME, HELP = "images", "fetch", "identification photos for the varieties you grow (Wikimedia Commons)"


def add_arguments(parser):
    parser.add_argument("--only", metavar="TEXT", help="only varieties whose name contains TEXT")
    parser.add_argument("--sleep", type=float, default=5.0, metavar="SECONDS",
                        help="pause before each request (default 5)")
    parser.add_argument("--folder", metavar="DIR", help="where the photos go (default DATA/local/photos)")


def run(a, out):
    root = db.data_dir(a.data_dir)
    folder = os.path.abspath(a.folder) if a.folder else images.photo_folder(root)
    connection = db.connect(root, readonly=True)
    try:
        if a.dry_run:
            varieties = images.enabled_varieties(connection, a.only)
            out.info("Would look for photos of %d variet%s in %s." % (len(varieties), "y" if len(varieties) == 1
                                                                       else "ies", folder))
            return OK
        result = images.fetch_photos(connection, folder, only=a.only, pause_seconds=a.sleep, say=out.info)
    finally:
        connection.close()

    for key in result["rejected"]:
        out.info("remembered %s as a wrong pick (you deleted it)" % key)
    out.info("%d of %d photos present in %s (%d new)." % (result["present"], result["wanted"], folder,
                                                          len(result["fetched"])))
    if result["present"] < result["wanted"]:
        out.info("Some are missing (the 'none' and 'failed' lines above); run again to fill the gaps: present photos "
                 "are kept.")
    out.info("Next: `garden report build` uses them.")
    return PROBLEMS if result["failed"] else OK
