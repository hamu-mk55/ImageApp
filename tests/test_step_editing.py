from __future__ import annotations

import unittest

import numpy as np

from test_support import SOURCE_ROOT  # noqa: F401

from inspection_core.execution import RecipeRunner
from inspection_core.recipe import Recipe, default_step
from recipe_editor.choice_models import build_template_match_choices
from recipe_editor.step_editing import build_parameter_definitions, build_preview
from recipe_editor.view_resolver import resolve_step_view


class StepEditingTests(unittest.TestCase):
    def test_template_match_choices_disambiguate_duplicate_names(self):
        first = default_step("TemplateMatch", "照合")
        ignored = default_step("Threshold")
        second = default_step("TemplateMatch", "照合")

        choices = build_template_match_choices([first, ignored, second])

        self.assertEqual(choices[0]["label"], "照合 (01)")
        self.assertEqual(choices[1]["label"], "照合 (03)")

    def test_judge_parameter_definitions_use_previous_enabled_steps(self):
        measured = default_step("Threshold", "二値化")
        judge = default_step("OkNgJudge")
        recipe = Recipe(steps=[measured, judge])

        definitions = build_parameter_definitions(recipe, judge)

        self.assertEqual(
            definitions["data_step_id"]["choices"][1],
            {"value": measured["step_id"], "label": "二値化"},
        )
        self.assertEqual(
            definitions["data_key"]["choices_by_value"][measured["step_id"]],
            [{"value": "threshold", "label": "しきい値 (threshold)"}],
        )

    def test_preview_does_not_mutate_recipe(self):
        threshold = default_step("Threshold")
        recipe = Recipe(steps=[threshold])
        original_params = threshold["params"].copy()
        image = np.zeros((8, 8, 3), dtype=np.uint8)

        values, preview = build_preview(recipe, threshold, {"thresh": 80}, image)

        self.assertEqual(values, {"thresh": 80})
        self.assertEqual(threshold["params"], original_params)
        self.assertEqual(preview.shape, image.shape[:2])


class ViewResolverTests(unittest.TestCase):
    def test_resolves_original_input_and_output_views(self):
        threshold = default_step("Threshold")
        recipe = Recipe(steps=[threshold])
        image = np.full((6, 6, 3), 200, dtype=np.uint8)
        result = RecipeRunner().run(recipe, image)

        self.assertIs(resolve_step_view(recipe, result, image, threshold["step_id"], "原画像"), image)
        input_view = resolve_step_view(recipe, result, image, threshold["step_id"], "入力")
        output_view = resolve_step_view(recipe, result, image, threshold["step_id"], "出力")
        self.assertIs(input_view, image)
        self.assertEqual(output_view.ndim, 2)


if __name__ == "__main__":
    unittest.main()
