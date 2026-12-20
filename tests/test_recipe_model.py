from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from test_support import SOURCE_ROOT  # noqa: F401

from inspection_core.recipe import (
    Recipe,
    default_step,
    load_recipe,
    recipe_from_data,
    save_recipe,
    validate_recipe,
)


class RecipeModelTests(unittest.TestCase):
    def test_default_step_has_unique_id_and_registered_defaults(self):
        first = default_step("Threshold")
        second = default_step("Threshold")

        self.assertNotEqual(first["step_id"], second["step_id"])
        self.assertEqual(first["type"], "Threshold")
        self.assertEqual(first["params"], {"thresh": 127})
        self.assertEqual(first["input_image"], {"source": "previous"})

    def test_recipe_schema_has_no_export_configuration(self):
        data = Recipe().to_dict()

        self.assertNotIn("export", data)
        self.assertFalse(hasattr(Recipe(), "export"))

    def test_csv_output_selection_round_trip(self):
        step = default_step("Threshold")
        recipe = Recipe(
            steps=[step],
            csv_output_enabled=[{"step_id": step["step_id"], "key": "threshold"}],
        )

        loaded = recipe_from_data(recipe.to_dict())

        self.assertEqual(loaded.csv_output_enabled, recipe.csv_output_enabled)

    def test_csv_output_defaults_to_off(self):
        step = default_step("Threshold")

        loaded = recipe_from_data(Recipe(steps=[step]).to_dict())

        self.assertEqual(loaded.csv_output_enabled, [])

    def test_bare_step_array_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "JSONオブジェクト"):
            recipe_from_data([{"step": "Threshold", "params": {"thresh": 90}}])

    def test_version_1_recipe_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "未対応"):
            recipe_from_data({"version": "1.0", "steps": []})

    def test_future_schema_version_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "未対応"):
            recipe_from_data({"schema_version": "3.0", "steps": []})

    def test_reference_must_point_to_previous_enabled_step(self):
        first = default_step("Threshold")
        second = default_step("Threshold")
        second["input_image"] = {
            "source": "step",
            "step_id": "missing",
            "image_key": "output",
        }

        with self.assertRaisesRegex(ValueError, "参照先"):
            validate_recipe(Recipe(steps=[first, second]))

    def test_unknown_recipe_fields_are_rejected(self):
        data = Recipe(steps=[default_step("RightEdgeScan")]).to_dict()
        data["rois"] = [{"roi_id": "r_old"}]

        with self.assertRaisesRegex(ValueError, "未定義のレシピ項目"):
            recipe_from_data(data)

    def test_unknown_step_fields_are_rejected(self):
        data = Recipe(steps=[default_step("RightEdgeScan")]).to_dict()
        data["steps"][0]["roi_ids"] = []

        with self.assertRaisesRegex(ValueError, "未定義のステップ項目"):
            recipe_from_data(data)

    def test_judge_requires_expression_or_explicit_step_reference(self):
        judge = default_step("OkNgJudge")

        with self.assertRaisesRegex(ValueError, "判定式または参照ステップ"):
            validate_recipe(Recipe(steps=[judge]))

    def test_position_correction_requires_previous_template_match(self):
        threshold = default_step("Threshold")
        correction = default_step("PositionCorrection")
        correction["params"]["match_step_id"] = threshold["step_id"]

        with self.assertRaisesRegex(ValueError, "TemplateMatchではありません"):
            validate_recipe(Recipe(steps=[threshold, correction]))

    def test_save_and_load_round_trip_preserves_unicode(self):
        recipe = Recipe(recipe_name="外観検査 あいう", steps=[default_step("Threshold")])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "レシピ.json"
            save_recipe(recipe, path)
            loaded = load_recipe(path)

            self.assertEqual(loaded.to_dict(), recipe.to_dict())
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(raw["recipe_name"], "外観検査 あいう")


if __name__ == "__main__":
    unittest.main()
