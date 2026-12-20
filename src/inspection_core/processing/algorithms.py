"""Image-analysis and feature-detection algorithms."""

from __future__ import annotations

import cv2
import numpy as np

from inspection_core.processing.common import ProcessingStep, StepResult, StepValidationError


class RightEdgeScanStep(ProcessingStep):
    type_name = "RightEdgeScan"
    metric_definitions = {
        "edge_x": "右端X座標",
        "window_left": "検査窓 left",
        "window_top": "検査窓 top",
        "window_right": "検査窓 right",
        "window_bottom": "検査窓 bottom",
    }
    params = {
        "window_left": {"type": "int", "default": 0, "min": 0, "max": 100000, "label": "検査窓 left"},
        "window_top": {"type": "int", "default": 0, "min": 0, "max": 100000, "label": "検査窓 top"},
        "window_right": {"type": "int", "default": 640, "min": 1, "max": 100000, "label": "検査窓 right"},
        "window_bottom": {"type": "int", "default": 200, "min": 1, "max": 100000, "label": "検査窓 bottom"},
        "black_thresh": {"type": "int", "default": 5, "min": 1, "max": 100000, "label": "黒画素数しきい値"},
        "luminance_thresh": {"type": "int", "default": 128, "min": 1, "max": 255, "label": "黒とみなす輝度"},
    }

    @classmethod
    def validate_params(cls, values, image_shape=None):
        result = super().validate_params(values, image_shape)
        left, top = result["window_left"], result["window_top"]
        right, bottom = result["window_right"], result["window_bottom"]
        if left >= right or top >= bottom:
            raise StepValidationError("検査窓は left < right、top < bottom にしてください")
        if image_shape is not None:
            height, width = image_shape[:2]
            if right > width or bottom > height:
                raise StepValidationError(f"検査窓が画像範囲外です（画像: {width} x {height}）")
        if result["black_thresh"] > bottom - top:
            raise StepValidationError("黒画素数しきい値は検査窓の高さ以下にしてください")
        return result

    def run_result(self, input_image, params, context):
        if input_image.dtype != np.uint8 or input_image.ndim not in (2, 3):
            raise StepValidationError("RightEdgeScan は uint8 のグレー/BGR画像のみ処理できます")
        values = self.validate_params(params, input_image.shape)
        gray = input_image if input_image.ndim == 2 else cv2.cvtColor(input_image, cv2.COLOR_BGR2GRAY)
        left, top, right, bottom = (
            values[key]
            for key in ("window_left", "window_top", "window_right", "window_bottom")
        )
        black = gray[top:bottom, left:right] < values["luminance_thresh"]
        counts = np.count_nonzero(black, axis=0)
        matches = np.flatnonzero(counts >= values["black_thresh"])
        edge_x = int(left + matches[-1]) if matches.size else None

        output = input_image.copy()
        preview = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
        cv2.rectangle(preview, (left, top), (right - 1, bottom - 1), (0, 255, 255), 2)
        if edge_x is not None:
            cv2.line(preview, (edge_x, 0), (edge_x, gray.shape[0] - 1), (255, 0, 0), 2)
        metrics = {
            "edge_x": edge_x,
            "window_left": left,
            "window_top": top,
            "window_right": right,
            "window_bottom": bottom,
        }
        return StepResult(output_image=output, images={"preview": preview}, metrics=metrics)
