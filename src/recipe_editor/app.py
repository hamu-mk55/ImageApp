"""Tkinter application for building and running rule-based image recipes."""

from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from inspection_core.execution import RecipeRunner, read_color_image
from inspection_core.batch_export import build_result_columns, result_value
from inspection_core.model_folder import load_model_folder, save_model_folder
from inspection_core.processing import STEP_CLASSES
from inspection_core.recipe import (
    Recipe,
    default_step,
    validate_recipe,
)
from recipe_editor.choice_models import (
    build_input_source_choices,
)
from recipe_editor.editor_session import EditorSession
from recipe_editor.image_browser import ImageBrowserState, list_image_files
from recipe_editor.app_layout import AppLayoutMixin
from recipe_editor import recipe_commands
from recipe_editor.batch_actions import BatchActionsMixin, csv_output_identities
from recipe_editor.step_editing import build_parameter_definitions, build_preview
from recipe_editor.view_resolver import resolve_step_view
from recipe_editor.widgets import ParamDialog, StepTypeDialog


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RECIPE_DIRECTORY = PROJECT_ROOT / "recipe"
DEFAULT_IMAGE_DIRECTORY = PROJECT_ROOT / "images"


def existing_initial_directory(path: Path) -> str | None:
    """Return a dialog initial directory only when it exists."""
    return str(path) if path.is_dir() else None


class ImageProcessingApp(AppLayoutMixin, BatchActionsMixin, tk.Tk):
    project_root = PROJECT_ROOT

    def __init__(self):
        super().__init__()
        self.title("画像処理フローGUI")
        self.geometry("1280x760")
        self.minsize(980, 620)
        self.session = EditorSession()
        self.image = None
        self.image_path: str | None = None
        self.image_browser = ImageBrowserState()
        self._active_param_dialog = None
        self._build_menu()
        self._build_layout()
        self._refresh_all()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    @property
    def recipe(self):
        return self.session.recipe

    @recipe.setter
    def recipe(self, value):
        self.session.recipe = value

    @property
    def model_folder(self):
        return self.session.model_folder

    @model_folder.setter
    def model_folder(self, value):
        self.session.model_folder = value

    @property
    def run_result(self):
        return self.session.run_result

    @run_result.setter
    def run_result(self, value):
        self.session.run_result = value

    @property
    def selected_step_id(self):
        return self.session.selected_step_id

    @selected_step_id.setter
    def selected_step_id(self, value):
        self.session.selected_step_id = value

    @property
    def dirty(self):
        return self.session.dirty

    @dirty.setter
    def dirty(self, value):
        self.session.dirty = value

    def _apply_change(self, change, message="変更しました", error_title="変更エラー",
                      image_shape="current", raise_on_error=False):
        shape = self.image.shape if image_shape == "current" and self.image is not None else None
        try:
            result = self.session.apply_change(change, shape)
        except (ValueError, RuntimeError) as exc:
            self._refresh_all()
            if raise_on_error:
                raise ValueError(str(exc)) from None
            messagebox.showerror(error_title, str(exc))
            return False, None
        self._refresh_all()
        self.status_var.set(message)
        return True, result

    def _dialog_is_open(self):
        dialog = self._active_param_dialog
        return dialog is not None and dialog.winfo_exists()

    def _focus_active_dialog(self):
        if not self._dialog_is_open():
            return False
        self._active_param_dialog.lift()
        self._active_param_dialog.focus_set()
        return True

    @staticmethod
    def _step_by_id(recipe, step_id):
        step = next((item for item in recipe.steps if item["step_id"] == step_id), None)
        if step is None:
            raise ValueError("編集中のステップは既に存在しません")
        return step

    def undo(self):
        if self._focus_active_dialog():
            return
        if not self.session.undo():
            return
        self._refresh_all()
        self.status_var.set("変更を元に戻しました。")

    def redo(self):
        if self._focus_active_dialog():
            return
        if not self.session.redo():
            return
        self._refresh_all()
        self.status_var.set("変更をやり直しました。")

    def _selected_step(self):
        return self.session.selected_step()

    def _refresh_all(self):
        selected = self.selected_step_id
        scroll_position = self.flow_tree.yview()
        expected_ids = {step["step_id"] for step in self.recipe.steps}
        for item_id in self.flow_tree.get_children():
            if item_id not in expected_ids:
                self.flow_tree.delete(item_id)
        for i, step in enumerate(self.recipe.steps):
            result = self.run_result.steps.get(step["step_id"]) if self.run_result else None
            status = "未実行" if result is None else result.judgement or result.status
            values = ("●" if step.get("enabled", True) else "－", f"{i + 1:02d}. {step['name']}", status)
            if self.flow_tree.exists(step["step_id"]):
                self.flow_tree.item(step["step_id"], values=values)
                self.flow_tree.move(step["step_id"], "", i)
            else:
                self.flow_tree.insert("", i, iid=step["step_id"], values=values)
        if selected and self.flow_tree.exists(selected):
            self.flow_tree.selection_set(selected)
        elif self.recipe.steps:
            self.selected_step_id = self.recipe.steps[0]["step_id"]
            self.flow_tree.selection_set(self.selected_step_id)
        else:
            self.selected_step_id = None
        self._refresh_detail()
        self._refresh_image_navigation()
        if scroll_position:
            self.flow_tree.yview_moveto(scroll_position[0])
        self._refresh_title()

    def _refresh_title(self):
        self.title(f"画像処理フローGUI - {self.recipe.recipe_name}{' *' if self.dirty else ''}")

    def _on_select(self, _event=None):
        selection = self.flow_tree.selection()
        if selection:
            self.selected_step_id = selection[0]
            self._refresh_detail()
            self._show_selected_view()

    def _refresh_detail(self):
        step = self._selected_step()
        self.result_tree.delete(*self.result_tree.get_children())
        self.param_text.configure(state="normal")
        self.param_text.delete("1.0", "end")
        if not step:
            self.name_var.set("")
            self.param_text.configure(state="disabled")
            return
        self.name_var.set(step["name"])
        self.enabled_var.set(step.get("enabled", True))
        index = self.recipe.steps.index(step)
        source_choices = build_input_source_choices(self.recipe.steps[:index])
        self.source_display_to_value = {
            choice["label"]: choice["value"] for choice in source_choices
        }
        self.source_value_to_display = {
            choice["value"]: choice["label"] for choice in source_choices
        }
        self.source_combo.configure(values=[choice["label"] for choice in source_choices])
        reference = step.get("input_image", {"source": "previous"})
        source_value = (
            reference.get("step_id")
            if reference.get("source") == "step"
            else reference.get("source", "previous")
        )
        self.source_var.set(self.source_value_to_display.get(source_value, source_value))
        detail = {"params": step.get("params", {})}
        self.param_text.insert("1.0", json.dumps(detail, ensure_ascii=False, indent=2))
        self.param_text.configure(state="disabled")
        step_result = None
        if self.run_result and step["step_id"] in self.run_result.steps:
            step_result = self.run_result.steps[step["step_id"]]
        columns = [
            column for column in build_result_columns(self.recipe)
            if column.step_id == step["step_id"]
        ]
        enabled_identities = csv_output_identities(self.recipe)
        for column in columns:
            enabled = column.identity in enabled_identities
            value = result_value(self.run_result, column) if step_result is not None else ""
            self.result_tree.insert(
                "", "end", iid=column.key,
                values=("●" if enabled else "－", column.key, value),
            )

    def apply_basic_settings(self):
        if self._focus_active_dialog():
            return
        step = self._selected_step()
        if not step:
            return
        step_id = step["step_id"]
        displayed_source = self.source_var.get()
        value = self.source_display_to_value.get(displayed_source, displayed_source)
        input_image = {"source": value} if value in {"original", "previous"} else {
            "source": "step", "step_id": value, "image_key": "output"
        }
        def change(recipe):
            target = self._step_by_id(recipe, step_id)
            recipe_commands.apply_basic_settings(
                target, self.name_var.get(), self.enabled_var.get(), input_image
            )
        self._apply_change(change, "基本設定を更新しました。", "設定エラー")

    def add_step(self):
        if self._focus_active_dialog():
            return
        step_type = StepTypeDialog.choose(self, list(STEP_CLASSES))
        if not step_type:
            return
        step = default_step(step_type)
        index = len(self.recipe.steps)
        if self._selected_step():
            index = self.recipe.steps.index(self._selected_step()) + 1
        def commit(values):
            def change(recipe):
                recipe_commands.insert_step(recipe, min(index, len(recipe.steps)), step, values)
                self.selected_step_id = step["step_id"]
            self._apply_change(change, f"{step_type} を追加しました。", raise_on_error=True)
        self._open_param_dialog(step, commit, insertion_index=index)

    def edit_selected_step(self):
        if self._focus_active_dialog():
            return
        step = self._selected_step()
        if not step:
            return
        step_id = step["step_id"]
        step_name = step["name"]
        def commit(values):
            def change(recipe):
                recipe_commands.update_step_params(self._step_by_id(recipe, step_id), values)
                self.selected_step_id = step_id
            self._apply_change(change, f"{step_name} を更新しました。", raise_on_error=True)
        self._open_param_dialog(step, commit)

    def _open_param_dialog(self, step, commit, insertion_index=None):
        param_defs = build_parameter_definitions(self.recipe, step, insertion_index)
        saved_view = self.image_canvas.copy_displayed_image()
        dialog_image = self.image
        def make_preview(values):
            return build_preview(
                self.recipe, step, values, self.image, self.image_path, insertion_index
            )
        def on_ok(values):
            values, committed_view = make_preview(values)
            commit(values)
            if committed_view is not None:
                self.image_canvas.show_cv_image(committed_view)
        def on_apply(values):
            if self.image is None:
                raise ValueError("プレビューする画像を開いてください")
            _values, preview_view = make_preview(values)
            self.image_canvas.show_cv_image(preview_view)
            self.image_canvas.set_dialog_ref(None)
            self.status_var.set("一時プレビューです。OKで確定、キャンセルで復元します。")
        def on_cancel():
            if saved_view is not None and self.image is dialog_image:
                self.image_canvas.show_cv_image(saved_view)
            elif self.image is not None:
                self.image_canvas.show_cv_image(self.image)
            self.status_var.set("編集をキャンセルしました。")
        dialog = None
        def on_close():
            self.image_canvas.set_dialog_ref(None)
            if self._active_param_dialog is dialog:
                self._active_param_dialog = None
        def on_select_region(_name, path):
            if not path.strip():
                messagebox.showerror("画像読込エラー", "テンプレート画像を選択してください", parent=dialog)
                return
            try:
                template_image = read_color_image(path)
            except (OSError, ValueError) as exc:
                messagebox.showerror("画像読込エラー", str(exc), parent=dialog)
                return
            self.image_canvas.set_dialog_ref(None)
            self.image_canvas.show_cv_image(template_image, reset=True)
            self.image_canvas.set_dialog_ref(dialog)
            height, width = template_image.shape[:2]
            try:
                left, top, right, bottom = (
                    int(dialog.inputs[f"template_{key}"]["var"].get())
                    for key in ("left", "top", "right", "bottom")
                )
            except (TypeError, ValueError):
                pass
            else:
                # Zero right/bottom means the full template image extent.
                right, bottom = right or width, bottom or height
                if 0 <= left < right <= width and 0 <= top < bottom <= height:
                    self.image_canvas.set_selection_rect(left, top, right, bottom)
            self.status_var.set("テンプレート画像上をドラッグして領域を選択してください。")
        dialog = ParamDialog(
            self, step["name"], param_defs, step.get("params"),
            on_ok, on_apply, on_cancel, on_close, on_select_region,
        )
        self._active_param_dialog = dialog
        if step["type"] == "TemplateMatch":
            template_path = step.get("params", {}).get("template_path")
            if template_path:
                on_select_region("template_path", template_path)
            else:
                self.image_canvas.set_dialog_ref(None)
                self.status_var.set("テンプレート画像を選択してから領域を指定してください。")
        else:
            self.image_canvas.set_dialog_ref(dialog if self.image is not None else None)

    def remove_selected_step(self):
        if self._focus_active_dialog():
            return
        step = self._selected_step()
        if not step:
            return
        refs = recipe_commands.input_reference_names(self.recipe, step["step_id"])
        if refs:
            messagebox.showerror("削除できません", "次の参照を先に修正してください:\n" + "\n".join(refs))
            return
        if not messagebox.askyesno("削除", f"{step['name']} を削除しますか？"):
            return
        step_id = step["step_id"]
        def change(recipe):
            recipe_commands.remove_step(recipe, self._step_by_id(recipe, step_id))
            self.selected_step_id = None
        self._apply_change(change, "ステップを削除しました。")

    def duplicate_step(self):
        if self._focus_active_dialog():
            return
        step = self._selected_step()
        if not step:
            return
        step_id = step["step_id"]
        def change(recipe):
            duplicate = recipe_commands.duplicate_step(recipe, self._step_by_id(recipe, step_id))
            self.selected_step_id = duplicate["step_id"]
            return duplicate
        self._apply_change(change, "ステップを複製しました。")

    def toggle_step(self):
        if self._focus_active_dialog():
            return
        step = self._selected_step()
        if not step:
            return
        step_id = step["step_id"]
        self._apply_change(
            lambda recipe: recipe_commands.toggle_step(self._step_by_id(recipe, step_id)),
            "有効状態を切り替えました。", "無効化できません",
        )

    def move_step(self, direction):
        if self._focus_active_dialog():
            return
        step = self._selected_step()
        if not step:
            return
        step_id = step["step_id"]
        def change(recipe):
            if not recipe_commands.move_step(recipe, self._step_by_id(recipe, step_id), direction):
                raise ValueError("これ以上移動できません")
            self.selected_step_id = step_id
        self._apply_change(change, "ステップを移動しました。", "移動できません")

    def _execute(self, single_step=False):
        if self._focus_active_dialog():
            return
        if self.image is None:
            messagebox.showwarning("実行", "画像を開いてください。")
            return
        step = self._selected_step()
        target = step["step_id"] if step else None
        kwargs = {"only_step_id": target} if single_step else {}
        self.run_result = RecipeRunner().run(self.recipe.clone(), self.image, self.image_path, **kwargs)
        self._refresh_all()
        self._show_selected_view()
        if self.run_result.status == "ERROR":
            messagebox.showerror("実行エラー", self.run_result.error)
        self.status_var.set(f"実行完了: {self.run_result.overall_judgement} / {self.run_result.elapsed_ms:.1f} ms")

    def run_pipeline(self): self._execute()
    def run_single(self): self._execute(single_step=True)

    def _show_selected_view(self):
        if self.image is None:
            return
        image = resolve_step_view(
            self.recipe, self.run_result, self.image,
            self.selected_step_id, self.view_var.get(),
        )
        self.image_canvas.show_cv_image(image)

    def load_image(self):
        if self._focus_active_dialog():
            return
        options = {
            "filetypes": [("画像", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff"), ("すべて", "*.*")],
        }
        initial_directory = existing_initial_directory(DEFAULT_IMAGE_DIRECTORY)
        if initial_directory:
            options["initialdir"] = initial_directory
        path = filedialog.askopenfilename(**options)
        if not path:
            return
        try:
            image = read_color_image(path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("画像エラー", str(exc))
            return
        self.image = image
        self.image_path = path
        self.image_browser.set_single(path)
        if self.recipe.sample_image_path != path:
            self.session.apply_change(lambda recipe: setattr(recipe, "sample_image_path", path))
        else:
            self.run_result = None
        self.image_canvas.show_cv_image(self.image, reset=True)
        h, w = self.image.shape[:2]
        self.status_var.set(f"画像: {Path(path).name} ({w} x {h})")
        self._refresh_all()

    def load_image_folder(self):
        if self._focus_active_dialog():
            return
        options = {"title": "画像フォルダを選択してください"}
        initial_directory = existing_initial_directory(DEFAULT_IMAGE_DIRECTORY)
        if initial_directory:
            options["initialdir"] = initial_directory
        folder = filedialog.askdirectory(**options)
        if not folder:
            return
        try:
            paths = list_image_files(folder)
        except OSError as exc:
            messagebox.showerror("画像フォルダエラー", str(exc))
            return
        if not paths:
            messagebox.showwarning("画像フォルダ", "対象画像がありません。")
            return
        self.image_browser.set_folder(folder, paths)
        self._navigate_to_image(0, allow_auto_run=True, force=True)

    def previous_image(self):
        if self._focus_active_dialog() or self.image_browser.current_index is None:
            return
        self._navigate_to_image(self.image_browser.current_index - 1, allow_auto_run=True)

    def next_image(self):
        if self._focus_active_dialog() or self.image_browser.current_index is None:
            return
        self._navigate_to_image(self.image_browser.current_index + 1, allow_auto_run=True)

    def go_to_image_number(self, _event=None):
        if self._focus_active_dialog():
            return "break"
        text = self.image_number_var.get().strip()
        try:
            number = int(text)
        except ValueError:
            number = 0
        if not self.image_browser.contains_index(number - 1):
            self._refresh_image_navigation()
            messagebox.showwarning(
                "画像番号",
                f"1～{self.image_browser.count}の画像番号を入力してください。",
            )
            return "break"
        self._navigate_to_image(number - 1, allow_auto_run=True)
        return "break"

    def _navigate_to_image(self, index, *, allow_auto_run, force=False):
        if not self.image_browser.contains_index(index):
            return False
        if not force and index == self.image_browser.current_index:
            self._refresh_image_navigation()
            return True

        self.image_browser.current_index = index
        path = self.image_browser.current_path
        self.image_path = path
        self.image = None
        self.run_result = None
        self.coordinate_var.set("")
        try:
            image = read_color_image(path)
        except (OSError, ValueError) as exc:
            self.image_canvas.clear_image()
            self._refresh_all()
            self.status_var.set(f"画像読込エラー: {Path(path).name} - {exc}")
            messagebox.showerror("画像エラー", f"{Path(path).name}\n{exc}")
            return False

        self.image = image
        self.image_canvas.show_cv_image(image, reset=True)
        self._refresh_all()
        height, width = image.shape[:2]
        self.status_var.set(f"画像: {Path(path).name} ({width} x {height})")
        if allow_auto_run and self.auto_run_on_navigation_var.get():
            self.run_pipeline()
        return True

    def _refresh_image_navigation(self):
        count = self.image_browser.count
        index = self.image_browser.current_index
        has_position = index is not None and 0 <= index < count
        self.image_number_var.set(str(index + 1) if has_position else "")
        self.image_count_var.set(f"/ {count}" if count else "")
        self.image_number_entry.configure(state="normal" if count else "disabled")
        self.previous_image_button.configure(
            state="normal" if has_position and index > 0 else "disabled"
        )
        self.next_image_button.configure(
            state="normal" if has_position and index < count - 1 else "disabled"
        )
        run_state = "normal" if self.image is not None else "disabled"
        self.top_run_button.configure(state=run_state)
        batch_state = "normal" if self.image_browser.source_mode == "folder" and count else "disabled"
        self.batch_run_button.configure(state=batch_state)
        self.run_menu.entryconfigure("単一ステップ", state=run_state)
        self.run_menu.entryconfigure("全実行", state=run_state)

    def _confirm_discard(self):
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel("未保存の変更", "変更を保存しますか？")
        if answer is None:
            return False
        return self.save_model() if answer else True

    def new_recipe(self):
        if self._focus_active_dialog():
            return
        if not self._confirm_discard():
            return
        name = simpledialog.askstring("新規レシピ", "レシピ名:", initialvalue="新しい検査レシピ")
        if name is None:
            return
        self.session.reset(Recipe(recipe_name=name or "新しい検査レシピ"))
        self.image = None; self.image_path = None
        self.image_browser.clear()
        self.image_canvas.clear_image()
        self._refresh_all()

    def save_model(self, save_as=False):
        if self._focus_active_dialog():
            return False
        directory = self.model_folder
        if save_as or not directory:
            directory = filedialog.askdirectory(
                title="モデルの保存先フォルダを選択してください",
                mustexist=False,
            )
        if not directory:
            return False
        try:
            saved_recipe = save_model_folder(self.recipe, directory)
        except Exception as exc:
            messagebox.showerror("保存エラー", str(exc))
            return False
        self.session.recipe = saved_recipe
        self.session.mark_saved(directory)
        if (
            saved_recipe.sample_image_path
            and self.image is not None
            and self.image_browser.source_mode != "folder"
        ):
            self.image_path = saved_recipe.sample_image_path
            self.image_browser.set_single(self.image_path, source_mode="sample")
        self._refresh_all()
        self.status_var.set(f"モデルフォルダへ保存しました: {directory}")
        return True

    def load_model(self):
        if self._focus_active_dialog():
            return
        if not self._confirm_discard():
            return
        options = {"title": "モデルフォルダを選択してください"}
        initial_directory = existing_initial_directory(DEFAULT_RECIPE_DIRECTORY)
        if initial_directory:
            options["initialdir"] = initial_directory
        directory = filedialog.askdirectory(**options)
        if not directory:
            return
        try:
            recipe = load_model_folder(directory)
        except Exception as exc:
            messagebox.showerror("読込エラー", str(exc))
            return
        self.session.reset(recipe, directory)
        self.image = None
        self.image_path = None
        self.image_browser.clear()
        self.image_canvas.clear_image()
        if recipe.sample_image_path and Path(recipe.sample_image_path).is_file():
            self.image_browser.set_single(recipe.sample_image_path, source_mode="sample")
            self._navigate_to_image(0, allow_auto_run=False, force=True)
        else:
            self._refresh_all()

    def _set_coordinate(self, text):
        self.coordinate_var.set(text)

    def _on_close(self):
        if self._focus_active_dialog():
            return
        if self._confirm_discard():
            self.destroy()

def main():
    ImageProcessingApp().mainloop()


if __name__ == "__main__":
    main()
