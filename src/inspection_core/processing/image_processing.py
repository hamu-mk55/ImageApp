"""Pixel-level image conversion and filtering steps."""

from __future__ import annotations

import cv2
import numpy as np

from inspection_core.processing.common import ProcessingStep, StepResult, StepValidationError


class ThresholdStep(ProcessingStep):
    type_name = "Threshold"
    metric_definitions = {"threshold": "しきい値"}
    params = {
        "thresh": {"type": "int", "default": 127, "min": 0, "max": 255, "label": "しきい値"}
    }

    def run_result(self, input_image, params, context):
        if input_image.dtype != np.uint8 or input_image.ndim not in (2, 3):
            raise StepValidationError("Threshold は uint8 のグレー/BGR画像のみ処理できます")
        values = self.validate_params(params, input_image.shape)
        gray = input_image if input_image.ndim == 2 else cv2.cvtColor(input_image, cv2.COLOR_BGR2GRAY)
        _, output = cv2.threshold(gray, values["thresh"], 255, cv2.THRESH_BINARY)
        return StepResult(output_image=output, metrics={"threshold": values["thresh"]})
