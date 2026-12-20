"""State and history for a recipe editing session, independent of Tkinter."""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any, TypeVar

from inspection_core.recipe import Recipe, recipe_from_data, validate_recipe


T = TypeVar("T")


class EditorSession:
    def __init__(self, recipe: Recipe | None = None):
        self.recipe = recipe or Recipe()
        self.model_folder: str | None = None
        self.selected_step_id: str | None = None
        self.dirty = False
        self.run_result: Any = None
        self._undo_stack: list[dict] = []
        self._redo_stack: list[dict] = []
        self._saved_recipe = self.recipe.to_dict()

    def selected_step(self):
        return next(
            (step for step in self.recipe.steps if step["step_id"] == self.selected_step_id),
            None,
        )

    def apply_change(
        self,
        change: Callable[[Recipe], T],
        image_shape=None,
    ) -> T:
        """Apply and validate one atomic recipe change.

        History and the selection are restored exactly when either the mutation or
        validation fails. Redo is discarded only after a successful real change.
        """
        before = self._snapshot()
        try:
            result = change(self.recipe)
            validate_recipe(self.recipe, image_shape)
        except Exception:
            self._restore(before)
            raise
        self._commit_snapshot(before)
        return result

    def _snapshot(self) -> dict:
        return {
            "recipe": self.recipe.to_dict(),
            "selected_step_id": self.selected_step_id,
        }

    def _restore(self, snapshot: dict) -> None:
        self.recipe = recipe_from_data(snapshot["recipe"])
        selected = snapshot.get("selected_step_id")
        self.selected_step_id = selected if any(
            step["step_id"] == selected for step in self.recipe.steps
        ) else None

    def _commit_snapshot(self, before: dict) -> bool:
        after = self._snapshot()
        if after["recipe"] == before["recipe"]:
            return False
        self._undo_stack.append(copy.deepcopy(before))
        self._undo_stack = self._undo_stack[-50:]
        self._redo_stack.clear()
        self.run_result = None
        self._update_dirty()
        return True

    def _update_dirty(self) -> None:
        self.dirty = self.recipe.to_dict() != self._saved_recipe

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        self._redo_stack.append(self._snapshot())
        self._restore(self._undo_stack.pop())
        self._update_dirty()
        self.run_result = None
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        self._undo_stack.append(self._snapshot())
        self._restore(self._redo_stack.pop())
        self._update_dirty()
        self.run_result = None
        return True

    def reset(self, recipe: Recipe, model_folder: str | None = None) -> None:
        self.recipe = recipe
        self.model_folder = model_folder
        self.selected_step_id = None
        self.dirty = False
        self.run_result = None
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._saved_recipe = self.recipe.to_dict()

    def mark_saved(self, model_folder: str) -> None:
        self.model_folder = model_folder
        self._saved_recipe = self.recipe.to_dict()
        self._update_dirty()
