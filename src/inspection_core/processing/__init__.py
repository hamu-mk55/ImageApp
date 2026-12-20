"""画像処理ステップとその登録情報。"""

from inspection_core.processing.algorithms import RightEdgeScanStep
from inspection_core.processing.common import ProcessingStep, StepResult, StepValidationError
from inspection_core.processing.image_processing import ThresholdStep
from inspection_core.processing.judgement import OkNgJudgeStep
from inspection_core.processing.matching import PositionCorrectionStep, TemplateMatchStep


STEP_CLASSES = {
    cls.type_name: cls
    for cls in (
        ThresholdStep,
        TemplateMatchStep,
        PositionCorrectionStep,
        RightEdgeScanStep,
        OkNgJudgeStep,
    )
}

__all__ = [
    "STEP_CLASSES",
    "ProcessingStep",
    "StepResult",
    "StepValidationError",
    "ThresholdStep",
    "TemplateMatchStep",
    "PositionCorrectionStep",
    "RightEdgeScanStep",
    "OkNgJudgeStep",
]
