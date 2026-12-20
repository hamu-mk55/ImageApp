"""Common types and validation shared by processing steps."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

import numpy as np


@dataclass
class StepResult:
    output_image: np.ndarray
    images: dict[str, np.ndarray] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    judgement: str | None = None
    status: str = "OK"
    elapsed_ms: float = 0.0
    error: str | None = None

    def __post_init__(self) -> None:
        self.images.setdefault("output", self.output_image)


class StepValidationError(ValueError):
    pass


class ProcessingStep:
    type_name = "ProcessingStep"
    params: dict[str, dict[str, Any]] = {}
    metric_definitions: dict[str, str] = {}

    def run_result(
        self, input_image: np.ndarray, params: Mapping[str, Any], context: Mapping[str, Any]
    ) -> StepResult:
        raise NotImplementedError

    @classmethod
    def defaults(cls) -> dict[str, Any]:
        return {key: definition.get("default") for key, definition in cls.params.items()}

    @classmethod
    def validate_params(
        cls, values: Mapping[str, Any], image_shape: tuple[int, ...] | None = None
    ) -> dict[str, Any]:
        unknown = set(values) - set(cls.params)
        if unknown:
            raise StepValidationError(f"未定義のパラメータ: {', '.join(sorted(unknown))}")
        result: dict[str, Any] = {}
        for key, definition in cls.params.items():
            value = values.get(key, definition.get("default"))
            if definition.get("required", True) and value is None:
                raise StepValidationError(f"{definition.get('label', key)} は必須です")
            ptype = definition.get("type", "str")
            try:
                if ptype == "int":
                    if isinstance(value, bool):
                        raise ValueError
                    value = int(value)
                elif ptype == "float":
                    value = float(value)
                elif ptype == "bool":
                    if isinstance(value, str):
                        value = value.lower() in {"1", "true", "yes", "on"}
                    else:
                        value = bool(value)
                elif ptype in {"str", "enum", "file"}:
                    value = str(value)
            except (TypeError, ValueError):
                raise StepValidationError(f"{definition.get('label', key)} の型が不正です") from None
            if "min" in definition and value < definition["min"]:
                raise StepValidationError(f"{definition.get('label', key)} は {definition['min']} 以上です")
            if "max" in definition and value > definition["max"]:
                raise StepValidationError(f"{definition.get('label', key)} は {definition['max']} 以下です")
            if ptype == "enum" and value not in definition.get("choices", []):
                raise StepValidationError(f"{definition.get('label', key)} の選択値が不正です")
            result[key] = value
        return result
