from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

import numpy as np

from test_support import SOURCE_ROOT, write_png  # noqa: F401

from inspection_core.batch_export import (
    build_result_columns,
    execute_folder,
    write_results_csv,
)
from inspection_core.recipe import Recipe, default_step
from recipe_editor.batch_actions import csv_output_identities


class BatchExportTests(unittest.TestCase):
    def test_enabled_csv_columns_are_read_directly_from_recipe(self):
        step = default_step("Threshold")
        recipe = Recipe(
            steps=[step],
            csv_output_enabled=[{"step_id": step["step_id"], "key": "threshold"}],
        )

        self.assertEqual(
            csv_output_identities(recipe),
            {(step["step_id"], "threshold")},
        )

    def test_duplicate_step_names_use_flow_number_in_headers(self):
        first = default_step("Threshold", "二値化")
        second = default_step("Threshold", "二値化")

        headers = [column.header for column in build_result_columns(Recipe(steps=[first, second]))]

        self.assertIn("01_二値化.threshold", headers)
        self.assertIn("02_二値化.threshold", headers)

    def test_execute_folder_continues_after_broken_image(self):
        threshold = default_step("Threshold")
        recipe = Recipe(steps=[threshold])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            good = root / "good.png"
            broken = root / "broken.png"
            write_png(good, np.zeros((4, 4, 3), dtype=np.uint8))
            broken.write_text("not an image", encoding="utf-8")

            results = execute_folder(recipe, [str(broken), str(good)])

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].status, "ERROR")
        self.assertEqual(results[1].status, "OK")

    def test_csv_contains_base_and_only_selected_result_columns(self):
        threshold = default_step("Threshold", "二値化")
        recipe = Recipe(steps=[threshold])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image_path = root / "画像.png"
            output_path = root / "results.csv"
            write_png(image_path, np.zeros((4, 4, 3), dtype=np.uint8))
            result = execute_folder(recipe, [str(image_path)])[0]
            selected = [
                column for column in build_result_columns(recipe)
                if column.key == "threshold"
            ]

            write_results_csv([result], selected, output_path)

            with output_path.open("r", encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))

        self.assertEqual(
            list(rows[0]),
            ["画像ファイル名", "全体判定", "エラー", "二値化.threshold"],
        )
        self.assertEqual(rows[0]["画像ファイル名"], "画像.png")
        self.assertEqual(rows[0]["二値化.threshold"], "127")


if __name__ == "__main__":
    unittest.main()
