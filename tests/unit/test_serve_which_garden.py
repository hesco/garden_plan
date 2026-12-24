"""garden serve says which garden it serves, and with no plan where it looked opens the Gardens page with a warning
rather than a traceback per page (#527)."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from garden import serve


class GardenToServeTest(unittest.TestCase):
    def test_with_a_plan_it_names_the_garden_and_how_it_was_chosen(self):
        with tempfile.TemporaryDirectory() as folder:
            data_folder = os.path.join(folder, "data")
            os.makedirs(os.path.join(data_folder, "local"))
            open(os.path.join(data_folder, "local", "garden.sqlite"), "w").close()

            served, words = serve.garden_to_serve(data_folder)

        self.assertEqual(served, data_folder)
        self.assertTrue(words.startswith("Serving the garden in "))
        self.assertIn("(--data-dir)", words)

    def test_without_a_plan_it_opens_the_gardens_page_and_says_what_to_do(self):
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.dict(os.environ, {"HOME": folder}):
                os.environ.pop("GARDEN_HOME", None)
                os.environ.pop("GARDEN_OPEN", None)
                served, words = serve.garden_to_serve(os.path.join(folder, "data"))

        self.assertIsNone(served)
        self.assertIn("No plan at ", words)
        self.assertIn("Opening the Gardens page", words)
        self.assertIn("garden gardens open NAME", words)


    def test_in_a_try_shell_without_a_plan_it_stops_with_the_cd_to_make(self):
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.dict(os.environ, {"HOME": folder, "GARDEN_TRY_FOLDER": folder}):
                os.environ.pop("GARDEN_HOME", None)
                os.environ.pop("GARDEN_OPEN", None)
                with self.assertRaises(serve.GardenError) as refused:
                    serve.garden_to_serve(os.path.join(folder, "code", "data"))

        self.assertIn("in a try shell, start garden serve from the try garden", str(refused.exception))
        self.assertIn('cd "$GARDEN_TRY_FOLDER/garden"', str(refused.exception))

class ServeWithoutAPlanTest(unittest.TestCase):
    def test_a_page_answers_instead_of_a_traceback(self):
        with tempfile.TemporaryDirectory() as folder:
            environment = dict(os.environ, HOME=folder, PYTHONPATH=ROOT)
            environment.pop("GARDEN_HOME", None)
            environment.pop("GARDEN_OPEN", None)
            server = subprocess.Popen([sys.executable, "-m", "garden", "serve", "--port", "8871"], cwd=folder,
                                      env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                time.sleep(3)
                with urllib.request.urlopen("http://127.0.0.1:8871/weeks") as response:
                    status = response.status
            finally:
                server.terminate()
                output, errors = server.communicate(timeout=10)

        self.assertEqual(status, 200)
        self.assertIn("WARN No plan at ", output)
        self.assertNotIn("Traceback", errors)


if __name__ == "__main__":
    unittest.main()
