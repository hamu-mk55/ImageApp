from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

from test_support import SOURCE_ROOT, write_png  # noqa: F401

from inspection_core.execution import (
    RecipeRunner,
    read_color_image,
)
from inspection_core.recipe import Recipe, default_step


class RecipeRunnerTests(unittest.TestCase):
    def test_pipeline_collects_metrics_and_overall_judgement(self):
        threshold = default_step("Threshold")
        judge = default_step("OkNgJudge")
        judge["params"]["expression"] = f"{threshold['step_id']}.threshold == 127"
        recipe = Recipe(steps=[threshold, judge])

        result = RecipeRunner().run(recipe, np.zeros((8, 8, 3), dtype=np.uint8))

        self.assertEqual(result.status, "OK")
        self.assertEqual(result.overall_judgement, "OK")
        self.assertEqual(result.steps[threshold["step_id"]].metrics["threshold"], 127)
        self.assertEqual(result.steps[judge["step_id"]].judgement, "OK")

    def test_single_step_execution_stops_after_target(self):
        first = default_step("Threshold")
        second = default_step("Threshold")
        recipe = Recipe(steps=[first, second])

        result = RecipeRunner().run(
            recipe,
            np.zeros((8, 8, 3), dtype=np.uint8),
            only_step_id=first["step_id"],
        )

        self.assertEqual(list(result.steps), [first["step_id"]])

    def test_runner_applies_inspection_window(self):
        scan = default_step("RightEdgeScan")
        scan["params"].update(
            window_left=2,
            window_top=1,
            window_right=9,
            window_bottom=9,
            black_thresh=3,
            luminance_thresh=128,
        )
        recipe = Recipe(steps=[scan])
        image = np.full((10, 10, 3), 255, dtype=np.uint8)
        image[2:7, 6] = 0

        result = RecipeRunner().run(recipe, image)

        metrics = result.steps[scan["step_id"]].metrics
        self.assertEqual(metrics["edge_x"], 6)
        self.assertEqual(metrics["window_left"], 2)

    def test_runner_executes_template_match_step(self):
        template = np.array(
            [[0, 30, 0], [80, 255, 20], [10, 60, 5]], dtype=np.uint8
        )
        image = np.zeros((12, 14, 3), dtype=np.uint8)
        image[5:8, 7:10] = template[:, :, None]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "照合テンプレート.png"
            write_png(path, template)
            match = default_step("TemplateMatch")
            match["params"]["template_path"] = str(path)

            result = RecipeRunner().run(Recipe(steps=[match]), image)

        self.assertEqual(result.status, "OK")
        metrics = result.steps[match["step_id"]].metrics
        self.assertGreater(metrics["match_score"], 0.999)
        self.assertAlmostEqual(metrics["match_x"], 7.0, places=1)
        self.assertAlmostEqual(metrics["match_y"], 5.0, places=1)

    def test_runner_corrects_image_using_template_match_pose(self):
        reference = np.zeros((18, 22), dtype=np.uint8)
        feature = np.array(
            [[10, 90, 20], [40, 255, 60], [5, 120, 30]], dtype=np.uint8
        )
        reference[3:6, 4:7] = feature
        inspection = np.zeros_like(reference)
        inspection[9:12, 11:14] = feature
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reference.png"
            write_png(path, reference)
            match = default_step("TemplateMatch")
            match["params"].update(
                template_path=str(path), template_left=4, template_top=3,
                template_right=7, template_bottom=6, subpixel=False,
            )
            correction = default_step("PositionCorrection")
            correction["params"].update(
                match_step_id=match["step_id"], interpolation="nearest"
            )

            result = RecipeRunner().run(Recipe(steps=[match, correction]), inspection)

        self.assertEqual(result.status, "OK")
        np.testing.assert_array_equal(
            result.steps[correction["step_id"]].output_image,
            reference,
        )


class ImageIoTests(unittest.TestCase):
    def test_read_color_image_converts_grayscale(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "日本語画像.png"
            gray = np.arange(25, dtype=np.uint8).reshape(5, 5)
            write_png(path, gray)

            loaded = read_color_image(path)

            self.assertEqual(loaded.shape, (5, 5, 3))
            np.testing.assert_array_equal(loaded[:, :, 0], gray)

    def test_read_color_image_rejects_alpha_channel(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "alpha.png"
            write_png(path, np.zeros((4, 4, 4), dtype=np.uint8))

            with self.assertRaisesRegex(ValueError, "アルファ"):
                read_color_image(path)

if __name__ == "__main__":
    unittest.main()
