from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

import numpy as np

from test_support import SOURCE_ROOT  # noqa: F401

from recipe_editor.choice_models import (
    build_input_source_choices,
    build_metric_choices,
    build_step_reference_choices,
)
from recipe_editor.widgets import ParamDialog, SelectableImageCanvas


class TemplateRegionDisplayTests(unittest.TestCase):
    def test_rectangle_follows_image_scale_and_pan(self):
        canvas = SelectableImageCanvas.__new__(SelectableImageCanvas)
        canvas._display_rect = (10, 20, 200, 160, 2)
        canvas.delete = Mock()
        canvas.create_rectangle = Mock(return_value=1)
        canvas.set_selection_rect(3, 4, 13, 14)
        self.assertEqual(canvas.create_rectangle.call_args.args, (16, 28, 36, 48))
        canvas._display_rect = (30, 40, 100, 80, 1)
        canvas._draw_selection_rect()
        self.assertEqual(canvas.create_rectangle.call_args.args, (33, 44, 43, 54))

    def test_closing_dialog_clears_saved_rectangle(self):
        canvas = SelectableImageCanvas.__new__(SelectableImageCanvas)
        canvas._selection_rect = (3, 4, 13, 14)
        canvas.delete = Mock()
        canvas.set_dialog_ref(None)
        self.assertIsNone(canvas._selection_rect)
        canvas.delete.assert_called_once_with("selection")

    def test_displayed_image_copy_is_independent(self):
        canvas = SelectableImageCanvas.__new__(SelectableImageCanvas)
        canvas._cv_image = np.zeros((2, 2), dtype="uint8")

        copied = canvas.copy_displayed_image()
        copied[0, 0] = 255

        self.assertEqual(canvas._cv_image[0, 0], 0)


class StepReferenceChoiceTests(unittest.TestCase):
    def test_input_sources_show_name_and_actual_flow_number(self):
        choices = build_input_source_choices(
            [
                {"step_id": "s_1", "type": "Threshold", "name": "二値化", "enabled": True},
                {"step_id": "s_disabled", "type": "Threshold", "name": "無効", "enabled": False},
                {"step_id": "s_3", "type": "RightEdgeScan", "name": "右端検出", "enabled": True},
            ]
        )

        self.assertEqual(
            choices,
            [
                {"value": "previous", "label": "直前の出力"},
                {"value": "original", "label": "原画像"},
                {"value": "s_1", "label": "二値化 (01)"},
                {"value": "s_3", "label": "右端検出 (03)"},
            ],
        )

    def test_choices_display_names_and_store_step_ids(self):
        steps = [
            {"step_id": "s_threshold", "type": "Threshold", "name": "二値化", "enabled": True},
            {"step_id": "s_scan", "type": "RightEdgeScan", "name": "右端検出", "enabled": True},
            {"step_id": "s_disabled", "type": "Threshold", "name": "無効", "enabled": False},
        ]

        choices = build_step_reference_choices(steps)

        self.assertEqual(
            choices,
            [
                {"value": "", "label": "（判定式を使用）"},
                {"value": "s_threshold", "label": "二値化"},
                {"value": "s_scan", "label": "右端検出"},
            ],
        )

    def test_duplicate_names_are_disambiguated_with_flow_numbers(self):
        choices = build_step_reference_choices(
            [
                {"step_id": "s_1", "type": "Threshold", "name": "検出", "enabled": True},
                {"step_id": "s_disabled", "type": "Threshold", "name": "無効", "enabled": False},
                {"step_id": "s_2", "type": "Threshold", "name": "検出", "enabled": True},
            ]
        )

        self.assertEqual(choices[1], {"value": "s_1", "label": "検出 (01)"})
        self.assertEqual(choices[2], {"value": "s_2", "label": "検出 (03)"})

    def test_enum_options_keep_values_separate_from_labels(self):
        options = ParamDialog.enum_options(
            {
                "choices": [
                    {"value": "s_scan", "label": "右端検出"},
                    "plain",
                ]
            }
        )

        self.assertEqual(options, [("s_scan", "右端検出"), ("plain", "plain")])

    def test_metric_choices_come_from_referenced_step_type(self):
        threshold = {
            "step_id": "s_threshold",
            "type": "Threshold",
        }

        choices = build_metric_choices(threshold)

        self.assertEqual(
            choices,
            [{"value": "threshold", "label": "しきい値 (threshold)"}],
        )

    def test_dependent_metric_enum_changes_with_step_selection(self):
        class FakeVar:
            def __init__(self, value):
                self.value = value

            def get(self):
                return self.value

            def set(self, value):
                self.value = value

        class FakeWidget:
            def __init__(self):
                self.values = []

            def configure(self, *, values):
                self.values = values

        dialog = ParamDialog.__new__(ParamDialog)
        source_var = FakeVar("右端検出")
        metric_var = FakeVar("edge_x")
        metric_widget = FakeWidget()
        dialog.param_defs = {
            "data_key": {
                "depends_on": "data_step_id",
                "choices_by_value": {
                    "s_scan": [{"value": "edge_x", "label": "右端X座標 (edge_x)"}],
                    "s_threshold": [{"value": "threshold", "label": "しきい値 (threshold)"}],
                },
            }
        }
        dialog.inputs = {
            "data_step_id": {
                "var": source_var,
                "label_to_value": {"右端検出": "s_scan", "二値化": "s_threshold"},
            },
            "data_key": {
                "var": metric_var,
                "widget": metric_widget,
                "label_to_value": {},
            },
        }

        dialog._refresh_dependent_enum("data_key")
        self.assertEqual(metric_var.get(), "右端X座標 (edge_x)")

        source_var.set("二値化")
        dialog._refresh_dependent_enum("data_key")
        self.assertEqual(metric_var.get(), "しきい値 (threshold)")
        self.assertEqual(dialog._stored_value("data_key"), "threshold")

    def test_dialog_destroy_notifies_owner_exactly_once(self):
        notifications = []
        dialog = ParamDialog.__new__(ParamDialog)
        dialog._closed = False
        dialog._on_close_callback = lambda: notifications.append("closed")

        with patch("tkinter.Toplevel.destroy") as base_destroy:
            dialog.destroy()
            dialog.destroy()

        self.assertEqual(notifications, ["closed"])
        base_destroy.assert_called_once_with()

    def test_file_parameter_uses_file_selection_dialog(self):
        class FakeVar:
            def __init__(self):
                self.value = ""

            def get(self):
                return self.value

            def set(self, value):
                self.value = value

        dialog = ParamDialog.__new__(ParamDialog)
        variable = FakeVar()
        dialog.param_defs = {
            "template_path": {
                "dialog_title": "テンプレート画像を選択してください",
                "filetypes": [("画像", "*.png")],
            }
        }
        dialog.inputs = {"template_path": {"var": variable}}

        with patch(
            "recipe_editor.widgets.filedialog.askopenfilename",
            return_value="C:/model/template.png",
        ) as chooser:
            dialog._select_file("template_path")

        self.assertEqual(variable.get(), "C:/model/template.png")
        self.assertEqual(
            chooser.call_args.kwargs["title"],
            "テンプレート画像を選択してください",
        )

    def test_template_rectangle_populates_template_region_parameters(self):
        class FakeVar:
            def __init__(self):
                self.value = None

            def set(self, value):
                self.value = value

        dialog = ParamDialog.__new__(ParamDialog)
        dialog.inputs = {
            name: {"var": FakeVar()}
            for name in (
                "template_left", "template_top", "template_right", "template_bottom"
            )
        }

        dialog.set_params_from_rect(
            {"left": 2, "top": 3, "right": 12, "bottom": 15,
             "x": 2, "y": 3, "width": 10, "height": 12}
        )

        self.assertEqual(dialog.inputs["template_left"]["var"].value, 2)
        self.assertEqual(dialog.inputs["template_top"]["var"].value, 3)
        self.assertEqual(dialog.inputs["template_right"]["var"].value, 12)
        self.assertEqual(dialog.inputs["template_bottom"]["var"].value, 15)


if __name__ == "__main__":
    unittest.main()
