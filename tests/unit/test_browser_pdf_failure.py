"""When the browser prints no PDF, garden says what the browser said and how it exited (#356, #366)."""

import io
import os
import sys
import tempfile
import unittest
from unittest import mock

from garden.db import GardenError
from garden.report import render


class BrowserPdfFailureTest(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.page = os.path.join(self.folder, "budget.html")

    def test_failure_names_the_exit_code_and_last_line(self):
        silent_browser = mock.Mock(returncode=21, stdout=b"starting\nERROR: could not write the PDF\n")

        with mock.patch("subprocess.run", return_value=silent_browser), \
                mock.patch.object(render, "PDF_HANDOFF_SECONDS", 0), \
                mock.patch.object(sys, "stderr", io.StringIO()) as server_log:
            with self.assertRaises(GardenError) as raised:
                render.print_with_system_chromium("msedge.exe", self.page, "<html><head></head></html>", {})

        self.assertIn("exit 21: ERROR: could not write the PDF", str(raised.exception))
        self.assertIn("starting", server_log.getvalue())

    def test_a_pdf_written_after_the_browser_exits_is_found(self):
        pdf_path = self.page[:-len(".html")] + ".pdf"

        def browser_hands_off(*args, **kwargs):
            with open(pdf_path, "wb") as pdf_file:
                pdf_file.write(b"%PDF-1.4")
            return mock.Mock(returncode=0, stdout=b"")

        with mock.patch("subprocess.run", side_effect=browser_hands_off):
            pdf_bytes = render.print_with_system_chromium("msedge.exe", self.page, "<html><head></head></html>", {})

        self.assertTrue(pdf_bytes.startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
