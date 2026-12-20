"""Recipe mutations used by the editor, independent of Tkinter widgets."""

from __future__ import annotations

import copy

from inspection_core.recipe import Recipe, default_step, step_reference_ids


def apply_basic_settings(step, name, enabled, input_image):
    step["name"] = name.strip() or step["type"]
    step["enabled"] = bool(enabled)
    step["input_image"] = copy.deepcopy(input_image)


def insert_step(recipe: Recipe, index: int, step, params) -> None:
    step["params"] = copy.deepcopy(params)
    recipe.steps.insert(index, step)


def update_step_params(step, params) -> None:
    step["params"] = copy.deepcopy(params)


def input_reference_names(recipe: Recipe, step_id: str) -> list[str]:
    """Return names of all steps that refer to ``step_id``."""
    return [
        step["name"]
        for step in recipe.steps
        if step_id in step_reference_ids(step)
    ]


def remove_step(recipe: Recipe, step) -> None:
    step_id = step["step_id"]
    recipe.steps.remove(step)
    recipe.csv_output_enabled = [
        item for item in recipe.csv_output_enabled
        if item["step_id"] != step_id
    ]


def set_csv_output_enabled(recipe: Recipe, enabled_identities) -> None:
    recipe.csv_output_enabled = [
        {"step_id": step_id, "key": key}
        for step_id, key in sorted(enabled_identities)
    ]


def duplicate_step(recipe: Recipe, step):
    duplicate = copy.deepcopy(step)
    duplicate["step_id"] = default_step(step["type"])["step_id"]
    duplicate["name"] = f"{step['name']} のコピー"
    recipe.steps.insert(recipe.steps.index(step) + 1, duplicate)
    return duplicate


def toggle_step(step) -> None:
    step["enabled"] = not step["enabled"]


def move_step(recipe: Recipe, step, direction: int) -> bool:
    index = recipe.steps.index(step)
    target = index + direction
    if target < 0 or target >= len(recipe.steps):
        return False
    recipe.steps[index], recipe.steps[target] = recipe.steps[target], recipe.steps[index]
    return True


