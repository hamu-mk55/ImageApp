"""GUI-independent preparation and preview logic for step parameter editing."""

from __future__ import annotations

import copy

from inspection_core.execution import RecipeRunner
from inspection_core.processing import STEP_CLASSES
from recipe_editor.choice_models import (
    build_metric_choices,
    build_step_reference_choices,
    build_template_match_choices,
)


def step_index(recipe, step, insertion_index=None):
    return insertion_index if insertion_index is not None else recipe.steps.index(step)


def build_parameter_definitions(recipe, step, insertion_index=None):
    """Build dialog definitions, including recipe-dependent reference choices."""
    definitions = copy.deepcopy(STEP_CLASSES[step["type"]].params)
    index = step_index(recipe, step, insertion_index)
    previous_steps = recipe.steps[:index]

    if step["type"] == "OkNgJudge":
        definitions["data_step_id"].update(
            type="enum",
            label="参照ステップ",
            choices=build_step_reference_choices(previous_steps),
        )
        definitions["data_key"].update(
            type="enum",
            label="判定データ",
            depends_on="data_step_id",
            choices_by_value={
                candidate["step_id"]: build_metric_choices(candidate)
                for candidate in previous_steps
                if candidate.get("enabled", True)
            },
        )
    elif step["type"] == "PositionCorrection":
        definitions["match_step_id"].update(
            type="enum",
            choices=build_template_match_choices(previous_steps),
        )
    return definitions


def build_preview(recipe, step, values, image, image_path=None, insertion_index=None):
    """Validate parameter values and execute a cloned recipe for preview."""
    step_class = STEP_CLASSES[step["type"]]
    values = step_class.validate_params(values, image.shape if image is not None else None)
    if image is None:
        return values, None

    preview_recipe = recipe.clone()
    target = next(
        (candidate for candidate in preview_recipe.steps if candidate["step_id"] == step["step_id"]),
        None,
    )
    if target is None:
        if insertion_index is None:
            raise ValueError("編集中のステップは既に存在しません")
        target = copy.deepcopy(step)
        target["params"] = values
        preview_recipe.steps.insert(min(insertion_index, len(preview_recipe.steps)), target)
    else:
        target["params"] = values

    result = RecipeRunner().run(
        preview_recipe, image, image_path, only_step_id=target["step_id"]
    )
    if result.status == "ERROR":
        raise ValueError(result.error)
    step_result = result.steps[target["step_id"]]
    return values, step_result.images.get("preview", step_result.output_image)
