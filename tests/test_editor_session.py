from __future__ import annotations

import copy
import unittest

from test_support import SOURCE_ROOT  # noqa: F401

from inspection_core.recipe import Recipe, default_step
from recipe_editor.editor_session import EditorSession
from recipe_editor import recipe_commands


class EditorSessionTests(unittest.TestCase):
    def test_undo_and_redo_restore_recipe_state(self):
        session = EditorSession(Recipe(recipe_name="最初"))
        session.apply_change(lambda recipe: setattr(recipe, "recipe_name", "変更後"))

        self.assertTrue(session.undo())
        self.assertEqual(session.recipe.recipe_name, "最初")
        self.assertTrue(session.redo())
        self.assertEqual(session.recipe.recipe_name, "変更後")

    def test_failed_change_restores_state_and_preserves_redo(self):
        step = default_step("Threshold")
        session = EditorSession(Recipe(recipe_name="正常", steps=[step]))
        session.apply_change(lambda recipe: setattr(recipe, "recipe_name", "変更後"))
        session.undo()
        session.selected_step_id = step["step_id"]
        run_result = object()
        session.run_result = run_result

        def make_duplicate_id(recipe):
            recipe.steps.append(copy.deepcopy(recipe.steps[0]))
            session.selected_step_id = None

        with self.assertRaisesRegex(ValueError, "step_id"):
            session.apply_change(make_duplicate_id)

        self.assertEqual(session.recipe.recipe_name, "正常")
        self.assertEqual(session.selected_step_id, step["step_id"])
        self.assertIs(session.run_result, run_result)
        self.assertTrue(session.redo())
        self.assertEqual(session.recipe.recipe_name, "変更後")

    def test_undo_to_saved_snapshot_clears_dirty(self):
        session = EditorSession(Recipe(recipe_name="最初"))
        session.apply_change(lambda recipe: setattr(recipe, "recipe_name", "保存状態"))
        session.mark_saved("recipe.json")
        session.apply_change(lambda recipe: setattr(recipe, "recipe_name", "未保存"))

        self.assertTrue(session.dirty)
        self.assertTrue(session.undo())
        self.assertFalse(session.dirty)
        self.assertTrue(session.redo())
        self.assertTrue(session.dirty)

    def test_sample_image_path_is_part_of_history(self):
        session = EditorSession(Recipe(sample_image_path="before.png"))
        session.apply_change(
            lambda recipe: setattr(recipe, "sample_image_path", "after.png")
        )

        self.assertEqual(session.recipe.sample_image_path, "after.png")
        self.assertTrue(session.undo())
        self.assertEqual(session.recipe.sample_image_path, "before.png")

    def test_undo_and_redo_restore_selection(self):
        first = default_step("Threshold")
        second = default_step("Threshold")
        session = EditorSession(Recipe(steps=[first, second]))
        session.selected_step_id = first["step_id"]

        def remove_first(recipe):
            recipe.steps.remove(recipe.steps[0])
            session.selected_step_id = second["step_id"]

        session.apply_change(remove_first)
        self.assertTrue(session.undo())
        self.assertEqual(session.selected_step_id, first["step_id"])
        self.assertTrue(session.redo())
        self.assertEqual(session.selected_step_id, second["step_id"])

    def test_invalid_reference_edits_leave_recipe_and_history_unchanged(self):
        def referenced_recipe():
            measured = default_step("Threshold")
            judge = default_step("OkNgJudge")
            judge["params"].update(
                data_step_id=measured["step_id"], data_key="threshold"
            )
            return Recipe(steps=[measured, judge])

        changes = (
            lambda recipe: recipe.steps.pop(0),
            lambda recipe: recipe.steps.reverse(),
            lambda recipe: recipe.steps[0].update(enabled=False),
            lambda recipe: recipe.steps[0].update(roi_ids=["missing"]),
        )
        for change in changes:
            with self.subTest(change=change):
                session = EditorSession(referenced_recipe())
                before = session.recipe.to_dict()

                with self.assertRaises(ValueError):
                    session.apply_change(change)

                self.assertEqual(session.recipe.to_dict(), before)
                self.assertFalse(session.undo())

    def test_reset_clears_selection_result_and_dirty_state(self):
        session = EditorSession()
        session.selected_step_id = "s_old"
        session.run_result = object()
        session.dirty = True

        session.reset(Recipe(recipe_name="読込"), "model-folder")

        self.assertEqual(session.recipe.recipe_name, "読込")
        self.assertEqual(session.model_folder, "model-folder")
        self.assertIsNone(session.selected_step_id)
        self.assertIsNone(session.run_result)
        self.assertFalse(session.dirty)


class RecipeCommandTests(unittest.TestCase):
    def test_duplicate_step_gets_new_id_and_adjacent_position(self):
        original = default_step("Threshold")
        recipe = Recipe(steps=[original])

        duplicate = recipe_commands.duplicate_step(recipe, original)

        self.assertNotEqual(duplicate["step_id"], original["step_id"])
        self.assertEqual(recipe.steps, [original, duplicate])

    def test_move_step(self):
        first = default_step("Threshold")
        second = default_step("Threshold")
        recipe = Recipe(steps=[first, second])

        self.assertTrue(recipe_commands.move_step(recipe, second, -1))

        self.assertEqual(recipe.steps[0], second)

    def test_removing_step_removes_its_csv_output_settings(self):
        step = default_step("Threshold")
        recipe = Recipe(
            steps=[step],
            csv_output_enabled=[{"step_id": step["step_id"], "key": "threshold"}],
        )

        recipe_commands.remove_step(recipe, step)

        self.assertEqual(recipe.csv_output_enabled, [])

    def test_basic_settings_store_internal_input_reference(self):
        step = default_step("Threshold")
        reference = {"source": "step", "step_id": "s_input", "image_key": "output"}

        recipe_commands.apply_basic_settings(step, "前処理", False, reference)

        self.assertEqual(step["name"], "前処理")
        self.assertFalse(step["enabled"])
        self.assertEqual(step["input_image"], reference)

    def test_reference_names_include_judge_direct_and_expression_references(self):
        measured = default_step("Threshold")
        measured["name"] = "測定"
        direct = default_step("OkNgJudge")
        direct["name"] = "直接判定"
        direct["params"].update(data_step_id=measured["step_id"], data_key="threshold")
        expression = default_step("OkNgJudge")
        expression["name"] = "式判定"
        expression["params"]["expression"] = f"{measured['step_id']}.threshold > 0"
        recipe = Recipe(steps=[measured, direct, expression])

        self.assertEqual(
            recipe_commands.input_reference_names(recipe, measured["step_id"]),
            ["直接判定", "式判定"],
        )


if __name__ == "__main__":
    unittest.main()
