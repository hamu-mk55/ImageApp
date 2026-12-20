from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from test_support import PROJECT_ROOT, SOURCE_ROOT  # noqa: F401

from recipe_editor.app import (
    DEFAULT_IMAGE_DIRECTORY,
    DEFAULT_RECIPE_DIRECTORY,
    existing_initial_directory,
)


class AppDefaultPathTests(unittest.TestCase):
    def test_default_dialog_directories_are_project_folders(self):
        self.assertEqual(DEFAULT_RECIPE_DIRECTORY, PROJECT_ROOT / "recipe")
        self.assertEqual(DEFAULT_IMAGE_DIRECTORY, PROJECT_ROOT / "images")

    def test_missing_initial_directory_is_omitted(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertIsNone(existing_initial_directory(Path(directory) / "missing"))

    def test_existing_initial_directory_is_returned(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(existing_initial_directory(Path(directory)), directory)


if __name__ == "__main__":
    unittest.main()
