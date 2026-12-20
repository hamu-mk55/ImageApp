"""Resolve images shown by the editor without depending on Tkinter."""

from __future__ import annotations

from inspection_core.execution import RecipeRunner


def resolve_step_view(recipe, run_result, original, selected_step_id, label):
    if label == "原画像" or run_result is None or selected_step_id is None:
        return original
    result = run_result.steps.get(selected_step_id)
    if result is None:
        return original
    step = next((item for item in recipe.steps if item["step_id"] == selected_step_id), None)
    if step is None:
        return original
    if label != "入力":
        image_key = {"出力": "output", "確認画像": "preview"}.get(label)
        return result.images.get(image_key, result.output_image)

    previous = original
    for candidate in recipe.steps:
        if candidate["step_id"] == selected_step_id:
            break
        candidate_result = run_result.steps.get(candidate["step_id"])
        if candidate.get("enabled", True) and candidate_result and candidate_result.status != "ERROR":
            previous = candidate_result.output_image
    try:
        return RecipeRunner._resolve_input(step, original, run_result.steps, previous)
    except Exception:
        # Preserve the editor's existing fallback when a stored result cannot resolve its input.
        return original
