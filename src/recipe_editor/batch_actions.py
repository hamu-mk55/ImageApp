"""GUI actions for CSV selection and folder batch execution."""

from __future__ import annotations

from pathlib import Path
from tkinter import messagebox

from inspection_core.batch_export import build_result_columns, execute_folder, write_results_csv
from recipe_editor import recipe_commands


def csv_output_identities(recipe) -> set[tuple[str, str]]:
    return {
        (item["step_id"], item["key"])
        for item in recipe.csv_output_enabled
    }


class BatchActionsMixin:
    def toggle_result_export(self):
        step = self._selected_step()
        selected_keys = self.result_tree.selection()
        if step is None or not selected_keys:
            return
        enabled = csv_output_identities(self.recipe)
        for key in selected_keys:
            identity = (step["step_id"], key)
            if identity in enabled:
                enabled.remove(identity)
            else:
                enabled.add(identity)
        self._apply_change(
            lambda recipe: recipe_commands.set_csv_output_enabled(recipe, enabled),
            "CSV出力項目を切り替えました。",
            "出力設定エラー",
        )

    def run_folder_and_export(self):
        if self._focus_active_dialog():
            return
        if self.image_browser.source_mode != "folder" or not self.image_browser.image_paths:
            messagebox.showwarning("フォルダ一括実行", "先に画像フォルダを開いてください。")
            return
        enabled = csv_output_identities(self.recipe)
        columns = [
            column for column in build_result_columns(self.recipe)
            if column.identity in enabled
        ]

        def progress(index, total, path):
            self.status_var.set(f"一括実行中: {index}/{total} - {Path(path).name}")
            self.update_idletasks()

        results = execute_folder(
            self.recipe, self.image_browser.image_paths, progress=progress
        )
        output_path = self.project_root / "results.csv"
        try:
            write_results_csv(results, columns, output_path)
        except OSError as exc:
            messagebox.showerror("CSV出力エラー", str(exc))
            self.status_var.set("CSV出力に失敗しました。")
            return
        error_count = sum(result.status == "ERROR" for result in results)
        self.status_var.set(
            f"一括実行完了: {len(results)}件（エラー {error_count}件） / {output_path}"
        )
        messagebox.showinfo(
            "フォルダ一括実行",
            f"{len(results)}件を実行し、結果を出力しました。\n"
            f"エラー: {error_count}件\n{output_path}",
        )
