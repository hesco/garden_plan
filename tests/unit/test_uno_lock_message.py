"""Tests for #311: when LibreOffice can't open a workbook, the message names the lock file to remove."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import uno_session      # noqa: E402

LOCK_TEXT = ",video_editor,marcus012,17.12.2026 22:08,file:///home/video_editor/.config/libreoffice/4;\n"


class CouldNotOpenMessageTest(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="garden-311-")
        self.workbook = os.path.join(self.folder, "garden_plan_2027.ods")
        open(self.workbook, "w").close()

    def tearDown(self):
        shutil.rmtree(self.folder)

    def test_with_a_lock_it_names_both_files_and_who_left_it(self):
        lock = os.path.join(self.folder, ".~lock.garden_plan_2027.ods#")
        with open(lock, "w") as lock_file:
            lock_file.write(LOCK_TEXT)

        lines = uno_session.could_not_open_message(self.workbook).splitlines()

        self.assertEqual(lines[0], "Unable to open: %s" % self.workbook)
        self.assertEqual(lines[1], "Remove this file: %s  (left by video_editor on marcus012, 17.12.2026 22:08)" % lock)
        self.assertIn("close it there instead", lines[2])

    def test_without_a_lock_it_says_the_file_may_be_damaged(self):
        lines = uno_session.could_not_open_message(self.workbook).splitlines()

        self.assertEqual(lines[0], "Unable to open: %s" % self.workbook)
        self.assertIn("may be damaged, or not a workbook", lines[1])
        self.assertNotIn("Remove this file", "\n".join(lines))

    def test_an_unreadable_lock_is_still_named(self):
        lock = os.path.join(self.folder, ".~lock.garden_plan_2027.ods#")
        open(lock, "w").close()

        message = uno_session.could_not_open_message(self.workbook)

        self.assertIn("Remove this file: %s\n" % lock, message)


if __name__ == "__main__":
    unittest.main()
