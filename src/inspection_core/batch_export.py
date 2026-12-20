"""Batch recipe execution and flat CSV result export."""

from __future__ import annotations

import csv
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from inspection_core.execution import RecipeRunner, RunResult, read_color_image
from inspection_core.processing import STEP_CLASSES
from inspection_core.recipe import Recipe


BASE_HEADERS = ("画像ファイル名", "全体判定", "エラー")
RESULT_FIELDS = (
    ("status", "status"),
    ("judgement", "judgement"),
    ("elapsed_ms", "elapsed_ms"),
    ("error", "error"),
)


@dataclass(frozen=True)
class ResultColumn:
    step_id: str
    key: str
    header: str

    @property
    def identity(self) -> tuple[str, str]:
        return self.step_id, self.key


def build_result_columns(recipe: Recipe) -> list[ResultColumn]:
    """Build stable selectable columns in flow and result-display order."""
    names = [step.get("name", step["type"]) for step in recipe.steps]
    columns = []
    for index, step in enumerate(recipe.steps, start=1):
        name = names[index - 1]
        prefix = f"{index:02d}_{name}" if names.count(name) > 1 else name
        keys = list(RESULT_FIELDS)
        keys[3:3] = STEP_CLASSES[step["type"]].metric_definitions.items()
        columns.extend(
            ResultColumn(step["step_id"], key, f"{prefix}.{key}")
            for key, _label in keys
        )
    return columns


def result_value(run_result: RunResult, column: ResultColumn):
    step_result = run_result.steps.get(column.step_id)
    if step_result is None:
        return ""
    if column.key == "status":
        return step_result.status
    if column.key == "judgement":
        return step_result.judgement or ""
    if column.key == "elapsed_ms":
        return f"{step_result.elapsed_ms:.3f}"
    if column.key == "error":
        return step_result.error or ""
    value = step_result.metrics.get(column.key, "")
    return "" if value is None else value


def execute_folder(
    recipe: Recipe,
    image_paths: Iterable[str],
    progress: Callable[[int, int, str], None] | None = None,
) -> list[RunResult]:
    paths = list(image_paths)
    results = []
    for index, path in enumerate(paths, start=1):
        if progress:
            progress(index, len(paths), path)
        try:
            image = read_color_image(path)
        except (OSError, ValueError) as exc:
            results.append(RunResult(
                image_path=path,
                overall_judgement="ERROR",
                status="ERROR",
                error=str(exc),
            ))
            continue
        results.append(RecipeRunner().run(recipe.clone(), image, path))
    return results


def write_results_csv(
    results: Iterable[RunResult],
    columns: Iterable[ResultColumn],
    output_path: str | os.PathLike[str],
) -> None:
    """Overwrite a UTF-8 BOM CSV atomically."""
    selected = list(columns)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(
                stream,
                fieldnames=[*BASE_HEADERS, *(column.header for column in selected)],
            )
            writer.writeheader()
            for run_result in results:
                row = {
                    "画像ファイル名": Path(run_result.image_path or "").name,
                    "全体判定": run_result.overall_judgement,
                    "エラー": run_result.error or "",
                }
                row.update(
                    (column.header, result_value(run_result, column))
                    for column in selected
                )
                writer.writerow(row)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, target)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise
