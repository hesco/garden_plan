"""`garden learn about SUBJECT`: lessons on a variety, crop, plant family or topic (#106).

A variety brings its crop's and its plant family's lessons too: "Kale 'Dwarf Siberian'" shows kale and Brassicaceae
resources; a crop shows its family's."""
from . import db, learning, paths
from .cli import OK, NOTHING
from .learn_now import print_lessons

TARGET, NAME, HELP = "learn", "about", "lessons on a variety, crop, plant family or topic"


def add_arguments(parser):
    parser.add_argument("subject", help="a variety (as in varieties), crop, family (Brassicaceae) or topic")


def run(args, out):
    data_folder = db.data_dir(args.data_dir)
    connection = db.connect(data_folder, readonly=True)
    try:
        taken_as, lessons = learning.lessons_about(connection, args.subject, paths.crop_reference(data_folder))
    finally:
        connection.close()
    out.info("%s (%s): %d lesson(s)" % (args.subject, taken_as, len(lessons)))
    print_lessons(out, lessons, "  ")
    return OK if lessons else NOTHING
