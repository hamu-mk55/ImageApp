from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from test_support import SOURCE_ROOT  # noqa: F401

from inspection_core.processing.algorithms import RightEdgeScanStep
from inspection_core.processing.common import StepValidationError
from inspection_core.processing.image_processing import ThresholdStep
from inspection_core.processing.judgement import OkNgJudgeStep
from inspection_core.processing.matching import PositionCorrectionStep, TemplateMatchStep


class ProcessingStepTests(unittest.TestCase):
    def test_threshold_converts_bgr_to_binary_image(self):
        image = np.array([[[0, 0, 0], [200, 200, 200]]], dtype=np.uint8)

        result = ThresholdStep().run_result(image, {"thresh": 100}, {})

        np.testing.assert_array_equal(result.output_image, np.array([[0, 255]], dtype=np.uint8))
        self.assertEqual(result.metrics, {"threshold": 100})
        self.assertIs(result.images["output"], result.output_image)

    def test_unknown_parameter_is_rejected(self):
        with self.assertRaisesRegex(StepValidationError, "未定義"):
            ThresholdStep.validate_params({"thresh": 100, "unknown": 1})

    def test_right_edge_scan_keeps_annotations_out_of_main_output(self):
        image = np.full((10, 10, 3), 255, dtype=np.uint8)
        image[2:8, 7] = 0
        params = {
            "window_left": 1,
            "window_top": 1,
            "window_right": 9,
            "window_bottom": 9,
            "black_thresh": 4,
            "luminance_thresh": 128,
        }

        result = RightEdgeScanStep().run_result(image, params, {})

        self.assertEqual(result.metrics["edge_x"], 7)
        self.assertNotIn("edge_coords", result.metrics)
        np.testing.assert_array_equal(result.output_image, image)
        self.assertFalse(np.array_equal(result.images["preview"], image))

    def test_template_match_reports_best_location_and_score(self):
        template = np.array(
            [
                [0, 20, 80, 10, 0],
                [5, 200, 255, 90, 15],
                [0, 70, 120, 30, 0],
                [40, 10, 220, 60, 5],
            ],
            dtype=np.uint8,
        )
        image = np.zeros((30, 40), dtype=np.uint8)
        image[12:16, 21:26] = template
        with tempfile.TemporaryDirectory() as directory:
            template_path = Path(directory) / "テンプレート.png"
            template_path.write_bytes(cv2.imencode(".png", template)[1].tobytes())
            params = TemplateMatchStep.defaults()
            params.update(template_path=str(template_path), subpixel=False)

            result = TemplateMatchStep().run_result(image, params, {})

        self.assertGreater(result.metrics["match_score"], 0.999)
        self.assertEqual(result.metrics["match_x"], 21.0)
        self.assertEqual(result.metrics["match_y"], 12.0)
        self.assertEqual(result.metrics["match_angle"], 0.0)
        np.testing.assert_array_equal(result.output_image, image)
        self.assertIn("preview", result.images)
        self.assertIn("score_map", result.images)

    def test_template_match_rejects_invalid_angle_range(self):
        params = TemplateMatchStep.defaults()
        params.update(template_path="template.png", angle_min=10, angle_max=-10)

        with self.assertRaisesRegex(StepValidationError, "最小値"):
            TemplateMatchStep.validate_params(params)

    def test_template_match_supports_rotation_search(self):
        template = np.array(
            [[0, 30, 90, 5], [10, 220, 60, 40], [80, 15, 255, 20]],
            dtype=np.uint8,
        )
        rotated = cv2.rotate(template, cv2.ROTATE_90_COUNTERCLOCKWISE)
        image = np.zeros((20, 24), dtype=np.uint8)
        image[8:12, 13:16] = rotated
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rotation.png"
            path.write_bytes(cv2.imencode(".png", template)[1].tobytes())
            params = TemplateMatchStep.defaults()
            params.update(
                template_path=str(path),
                angle_min=90,
                angle_max=90,
                subpixel=False,
            )

            result = TemplateMatchStep().run_result(image, params, {})

        self.assertGreater(result.metrics["match_score"], 0.999)
        self.assertEqual(result.metrics["match_x"], 13.0)
        self.assertEqual(result.metrics["match_y"], 8.0)
        self.assertEqual(result.metrics["match_angle"], 90.0)

    def test_template_match_supports_color_matching(self):
        template = np.array(
            [
                [[0, 0, 100], [0, 180, 0], [200, 0, 0]],
                [[30, 90, 10], [255, 220, 40], [5, 70, 190]],
            ],
            dtype=np.uint8,
        )
        image = np.zeros((12, 16, 3), dtype=np.uint8)
        image[4:6, 9:12] = template
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "color.png"
            path.write_bytes(cv2.imencode(".png", template)[1].tobytes())
            params = TemplateMatchStep.defaults()
            params.update(template_path=str(path), grayscale=False, subpixel=False)

            result = TemplateMatchStep().run_result(image, params, {})

        self.assertGreater(result.metrics["match_score"], 0.999)
        self.assertEqual(result.metrics["match_x"], 9.0)
        self.assertEqual(result.metrics["match_y"], 4.0)

    def test_template_match_uses_selected_region_and_reports_offsets(self):
        selected = np.array(
            [[10, 80, 20], [40, 255, 60], [5, 100, 30]], dtype=np.uint8
        )
        template_image = np.zeros((14, 18), dtype=np.uint8)
        template_image[4:7, 6:9] = selected
        image = np.zeros((20, 24), dtype=np.uint8)
        image[11:14, 15:18] = selected
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "region.png"
            path.write_bytes(cv2.imencode(".png", template_image)[1].tobytes())
            params = TemplateMatchStep.defaults()
            params.update(
                template_path=str(path), template_left=6, template_top=4,
                template_right=9, template_bottom=7, subpixel=False,
            )

            result = TemplateMatchStep().run_result(image, params, {})

        self.assertGreater(result.metrics["match_score"], 0.999)
        self.assertEqual(result.metrics["match_x"], 15.0)
        self.assertEqual(result.metrics["match_y"], 11.0)
        self.assertEqual(result.metrics["offset_x"], 9.0)
        self.assertEqual(result.metrics["offset_y"], 7.0)
        self.assertEqual(result.metrics["offset_theta"], 0.0)

    def test_template_match_rejects_region_outside_template_image(self):
        template = np.ones((5, 6), dtype=np.uint8)
        image = np.ones((10, 10), dtype=np.uint8)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "small.png"
            path.write_bytes(cv2.imencode(".png", template)[1].tobytes())
            params = TemplateMatchStep.defaults()
            params.update(template_path=str(path), template_right=7)

            with self.assertRaisesRegex(StepValidationError, "画像範囲外"):
                TemplateMatchStep().run_result(image, params, {})

    def test_position_correction_undoes_template_match_translation(self):
        image = np.zeros((16, 20), dtype=np.uint8)
        image[8:11, 12:15] = 255
        params = PositionCorrectionStep.defaults()
        params.update(match_step_id="match", interpolation="nearest")
        context = {
            "metrics": {
                "match": {
                    "offset_x": 5.0,
                    "offset_y": 4.0,
                    "offset_theta": 0.0,
                    "match_center_x": 13.5,
                    "match_center_y": 9.5,
                }
            }
        }

        result = PositionCorrectionStep().run_result(image, params, context)

        expected = np.zeros_like(image)
        expected[4:7, 7:10] = 255
        np.testing.assert_array_equal(result.output_image, expected)
        self.assertEqual(result.metrics["correction_x"], -5.0)
        self.assertEqual(result.metrics["correction_y"], -4.0)
        self.assertEqual(result.metrics["correction_theta"], -0.0)

    def test_position_correction_rejects_metrics_without_pose(self):
        params = PositionCorrectionStep.defaults()
        params["match_step_id"] = "threshold"

        with self.assertRaisesRegex(StepValidationError, "位置補正用"):
            PositionCorrectionStep().run_result(
                np.zeros((5, 5), dtype=np.uint8),
                params,
                {"metrics": {"threshold": {"threshold": 127}}},
            )

    def test_position_correction_undoes_rotation_about_match_center(self):
        reference = np.zeros((21, 21), dtype=np.uint8)
        reference[7:11, 9:12] = 180
        reference[10:13, 10:15] = 255
        rotation = cv2.getRotationMatrix2D((10.0, 10.0), 90.0, 1.0)
        inspection = cv2.warpAffine(
            reference, rotation, (21, 21), flags=cv2.INTER_NEAREST
        )
        params = PositionCorrectionStep.defaults()
        params.update(match_step_id="match", interpolation="nearest")
        context = {
            "metrics": {
                "match": {
                    "offset_x": 0.0,
                    "offset_y": 0.0,
                    "offset_theta": 90.0,
                    "match_center_x": 10.5,
                    "match_center_y": 10.5,
                }
            }
        }

        result = PositionCorrectionStep().run_result(inspection, params, context)

        np.testing.assert_array_equal(result.output_image, reference)

    def test_legacy_step_execution_api_is_not_exposed(self):
        step = ThresholdStep()

        self.assertFalse(hasattr(step, "run"))
        self.assertFalse(hasattr(step, "get_output_image"))
        self.assertFalse(hasattr(step, "get_metadata"))

    def test_judge_supports_metric_expression(self):
        image = np.zeros((4, 4), dtype=np.uint8)
        params = OkNgJudgeStep.defaults()
        params["expression"] = "scan.edge_x >= 5 and abs(scan.offset) < 2"

        result = OkNgJudgeStep().run_result(
            image,
            params,
            {"metrics": {"scan": {"edge_x": 7, "offset": -1}}},
        )

        self.assertEqual(result.status, "OK")
        self.assertEqual(result.judgement, "OK")

    def test_judge_rejects_unapproved_expression_syntax(self):
        image = np.zeros((4, 4), dtype=np.uint8)
        params = OkNgJudgeStep.defaults()
        params["expression"] = "__import__('os')"

        result = OkNgJudgeStep().run_result(image, params, {"metrics": {}})

        self.assertEqual(result.status, "ERROR")
        self.assertEqual(result.judgement, "ERROR")
        self.assertIn("許可されていない構文", result.error)

    def test_judge_reports_missing_metric_as_error(self):
        image = np.zeros((4, 4), dtype=np.uint8)
        params = OkNgJudgeStep.defaults()
        params["data_step_id"] = "scan"
        params["data_key"] = "edge_x"

        result = OkNgJudgeStep().run_result(image, params, {"metrics": {}})

        self.assertEqual(result.status, "ERROR")
        self.assertIn("測定値", result.error)

    def test_judge_rejects_inverted_range(self):
        params = OkNgJudgeStep.defaults()
        params.update(data_step_id="scan", min_value=10, max_value=5)

        with self.assertRaisesRegex(StepValidationError, "最小値は最大値以下"):
            OkNgJudgeStep.validate_params(params)


if __name__ == "__main__":
    unittest.main()
