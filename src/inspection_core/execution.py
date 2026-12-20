"""Recipe execution and image loading."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from inspection_core.processing import STEP_CLASSES, StepResult
from inspection_core.recipe import Recipe, validate_recipe


@dataclass
class RunResult:
    image_path: str | None
    steps: dict[str, StepResult] = field(default_factory=dict)
    overall_judgement: str = "OK"
    status: str = "OK"
    error: str | None = None
    elapsed_ms: float = 0.0
    started_at: str = ""

class RecipeRunner:
    def run(
        self,
        recipe: Recipe,
        original: np.ndarray,
        image_path: str | None = None,
        only_step_id: str | None = None,
    ) -> RunResult:
        started_clock = time.perf_counter()
        started_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        run_result = RunResult(image_path=image_path, started_at=started_at)
        try:
            validate_recipe(recipe, original.shape)
        except Exception as exc:
            run_result.status = run_result.overall_judgement = "ERROR"
            run_result.error = str(exc)
            run_result.elapsed_ms = (time.perf_counter() - started_clock) * 1000
            return run_result

        enabled = [step for step in recipe.steps if step.get("enabled", True)]
        if only_step_id:
            target_index = next((i for i, s in enumerate(enabled) if s["step_id"] == only_step_id), None)
            if target_index is None:
                run_result.status = run_result.overall_judgement = "ERROR"
                run_result.error = "実行対象のステップが見つからないか無効です"
                return run_result
            enabled = enabled[: target_index + 1]
        metrics: dict[str, dict[str, Any]] = {}
        last_output = original
        for step in enabled:
            step_id = step["step_id"]
            try:
                input_image = self._resolve_input(step, original, run_result.steps, last_output)
                instance = STEP_CLASSES[step["type"]]()
                step_started = time.perf_counter()
                context = {"metrics": metrics, "results": run_result.steps,
                           "step_id": step_id, "input_source": step.get("input_image")}
                result = instance.run_result(input_image, step.get("params", {}), context)
                result.elapsed_ms = (time.perf_counter() - step_started) * 1000
            except Exception as exc:
                result = StepResult(
                    output_image=last_output.copy(), status="ERROR", judgement="ERROR", error=str(exc)
                )
            run_result.steps[step_id] = result
            metrics[step_id] = result.metrics
            last_output = result.output_image
            if result.status == "ERROR":
                run_result.status = run_result.overall_judgement = "ERROR"
                run_result.error = f"{step.get('name', step_id)} ({step_id}): {result.error}"
                break

        if run_result.status != "ERROR":
            judgements = [item.judgement for item in run_result.steps.values() if item.judgement]
            run_result.overall_judgement = "NG" if "NG" in judgements else "OK"
        run_result.elapsed_ms = (time.perf_counter() - started_clock) * 1000
        return run_result

    @staticmethod
    def _resolve_input(step, original, results, previous):
        reference = step.get("input_image", {"source": "previous"})
        source = reference.get("source", "previous")
        if source == "original":
            return original
        if source == "previous":
            return previous
        target = results.get(reference.get("step_id"))
        if target is None or target.status == "ERROR":
            raise ValueError("参照画像を取得できません")
        image_key = reference.get("image_key", "output")
        if image_key not in target.images:
            raise ValueError(f"参照画像キーがありません: {image_key}")
        return target.images[image_key]


def read_color_image(path: str | Path) -> np.ndarray:
    # imdecode supports Japanese paths reliably on Windows.
    encoded = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(encoded, cv2.IMREAD_UNCHANGED)
    if image is None:
        raise ValueError("画像を読み込めません")
    if image.dtype != np.uint8:
        raise ValueError("16bit画像には対応していません")
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    if image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("アルファ付き、または未対応形式の画像です")
    return image
