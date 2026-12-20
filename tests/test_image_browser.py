from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from test_support import SOURCE_ROOT  # noqa: F401

from recipe_editor.image_browser import ImageBrowserState, list_image_files


class ImageFileListingTests(unittest.TestCase):
    def test_lists_supported_files_non_recursively_in_natural_order(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            for name in (
                "image_10.PNG",
                "image_2.jpg",
                "image_1.tiff",
                "notes.txt",
            ):
                (root / name).touch()
            child = root / "child"
            child.mkdir()
            (child / "image_0.png").touch()

            paths = list_image_files(root)

            self.assertEqual(
                [Path(path).name for path in paths],
                ["image_1.tiff", "image_2.jpg", "image_10.PNG"],
            )

    def test_supports_all_configured_extensions_case_insensitively(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            names = ["a.PNG", "b.JPG", "c.JPEG", "d.BMP", "e.TIF", "f.TIFF"]
            for name in names:
                (root / name).touch()

            self.assertEqual(
                {Path(path).name for path in list_image_files(root)},
                set(names),
            )


class ImageBrowserStateTests(unittest.TestCase):
    def test_folder_state_keeps_snapshot_and_position(self):
        state = ImageBrowserState()
        state.set_folder("C:/images", ["C:/images/a.png", "C:/images/b.png"])

        self.assertEqual(state.source_mode, "folder")
        self.assertEqual(state.selected_folder, "C:/images")
        self.assertEqual(state.current_index, 0)
        self.assertEqual(state.current_path, "C:/images/a.png")
        self.assertTrue(state.contains_index(1))
        self.assertFalse(state.contains_index(2))

    def test_single_image_replaces_folder_state(self):
        state = ImageBrowserState()
        state.set_folder("C:/images", ["C:/images/a.png"])
        state.set_single("C:/sample.png", source_mode="sample")

        self.assertEqual(state.source_mode, "sample")
        self.assertEqual(state.image_paths, ["C:/sample.png"])
        self.assertEqual(state.current_index, 0)
        self.assertIsNone(state.selected_folder)

    def test_clear_removes_transient_navigation_state(self):
        state = ImageBrowserState()
        state.set_single("C:/sample.png")

        state.clear()

        self.assertEqual(state.source_mode, "none")
        self.assertEqual(state.count, 0)
        self.assertIsNone(state.current_index)
        self.assertIsNone(state.current_path)


if __name__ == "__main__":
    unittest.main()
