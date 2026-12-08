"""#108: a legacy report stage that crashes with SIGSEGV as it exits, after writing its output, is accepted."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import stage_runner                                         # noqa: E402

# A stand-in for a LibreOffice stage: writes OUTPUT (a whole .ods, or a broken one), then dies like the bridge does.
STAGE = """
import os, signal, sys, zipfile
output, how = sys.argv[1], sys.argv[2]
if how != "nothing":
    with zipfile.ZipFile(output, "w") as workbook:
        workbook.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        if how == "whole":
            workbook.writestr("content.xml", "<office:document-content/>")
    if how == "broken":
        with open(output, "r+b") as damaged:
            damaged.truncate(10)
os.kill(os.getpid(), signal.SIGSEGV)
"""


class StageRunnerTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="garden-stage-")
        self.stage = os.path.join(self.folder, "stage.py")
        with open(self.stage, "w") as stage_file:
            stage_file.write(STAGE)
        self.output = os.path.join(self.folder, "out.ods")
        self.said = []

    def tearDown(self):
        shutil.rmtree(self.folder)

    def run_stage(self, how):
        stage_runner.run_stage([self.stage, self.output, how], output=self.output, say=self.said.append)

    def test_a_crash_after_a_whole_workbook_is_accepted(self):
        self.run_stage("whole")
        self.assertIn("its output is kept", self.said[0])
        self.assertEqual(len(self.said), 1, "accepted at once, not run again")

    def test_a_crash_with_a_broken_workbook_is_retried_then_fails(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_stage("broken")
        self.assertEqual(sum("running it again" in line for line in self.said), 2)

    def test_a_crash_before_writing_anything_fails(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_stage("nothing")

    def test_an_old_output_does_not_count(self):
        with zipfile.ZipFile(self.output, "w") as workbook:
            workbook.writestr("content.xml", "<x/>")
        os.utime(self.output, (1, 1))                       # written long before this attempt
        self.assertFalse(stage_runner.wrote_complete_output(self.output, started=1000))


if __name__ == "__main__":
    unittest.main()
