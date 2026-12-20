"""Reusable Tk widgets for the recipe editor."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional

import cv2
from PIL import Image, ImageTk


class SelectableImageCanvas(tk.Canvas):
    """OpenCV image viewer with fit, zoom, pan, pixel readout and ROI drag."""

    def __init__(self, master=None, width=400, height=300, coordinate_callback=None, **kwargs):
        super().__init__(master, width=width, height=height, bg="#161a20", highlightthickness=0, **kwargs)
        self.image_size = None
        self._dialog_ref = None
        self._cv_image = None
        self._photo = None
        self._display_rect = None
        self._fit_scale = 1.0
        self._zoom = 1.0
        self._pan = [0.0, 0.0]
        self._pan_start = None
        self.start_pos = self.end_pos = None
        self._rect_id = None
        self._selection_rect = None
        self.coordinate_callback = coordinate_callback
        self.bind("<ButtonPress-1>", self._on_mouse_press)
        self.bind("<B1-Motion>", self._on_mouse_move)
        self.bind("<ButtonRelease-1>", self._on_mouse_release)
        self.bind("<ButtonPress-2>", self._pan_press)
        self.bind("<B2-Motion>", self._pan_move)
        self.bind("<ButtonPress-3>", self._pan_press)
        self.bind("<B3-Motion>", self._pan_move)
        self.bind("<MouseWheel>", self._mouse_wheel)
        self.bind("<Motion>", self._motion)
        self.bind("<Configure>", lambda _event: self._draw_image())

    def set_image_size(self, shape):
        self.image_size = shape

    def set_dialog_ref(self, dialog):
        self._dialog_ref = dialog
        if dialog is None:
            self.start_pos = self.end_pos = None
            self._selection_rect = None
            self._delete_selection_rect()

    def set_selection_rect(self, left, top, right, bottom):
        """Display a half-open rectangle in image coordinates without editing parameters."""
        self.start_pos = self.end_pos = None
        self._selection_rect = (left, top, right, bottom)
        self._draw_selection_rect()

    def show_cv_image(self, img, reset=False):
        self._cv_image = img.copy()
        self.set_image_size(img.shape)
        if reset:
            self.fit_image()
        else:
            self._draw_image()

    def copy_displayed_image(self):
        """Return an isolated copy of the currently displayed image."""
        return None if self._cv_image is None else self._cv_image.copy()

    def clear_image(self):
        """Clear both the rendered image and all state used for interaction."""
        self._cv_image = None
        self._photo = None
        self._display_rect = None
        self.image_size = None
        self._zoom = 1.0
        self._pan = [0.0, 0.0]
        self._pan_start = None
        self.start_pos = self.end_pos = None
        self._selection_rect = None
        self._delete_selection_rect()
        self.delete("image")

    def fit_image(self):
        self._zoom = 1.0
        self._pan = [0.0, 0.0]
        self._draw_image()

    def zoom_in(self):
        self._zoom = min(self._zoom * 1.25, 16.0)
        self._draw_image()

    def zoom_out(self):
        self._zoom = max(self._zoom / 1.25, 0.1)
        self._draw_image()

    def _draw_image(self):
        self.delete("image")
        if self._cv_image is None or self.winfo_width() <= 1:
            return
        canvas_w, canvas_h = self.winfo_width(), self.winfo_height()
        img_h, img_w = self._cv_image.shape[:2]
        self._fit_scale = min(canvas_w / img_w, canvas_h / img_h)
        scale = self._fit_scale * self._zoom
        disp_w, disp_h = max(1, round(img_w * scale)), max(1, round(img_h * scale))
        offset_x = round((canvas_w - disp_w) / 2 + self._pan[0])
        offset_y = round((canvas_h - disp_h) / 2 + self._pan[1])
        image = self._cv_image
        pil = Image.fromarray(image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        resample = Image.Resampling.NEAREST if self._zoom >= 4 else Image.Resampling.LANCZOS
        self._photo = ImageTk.PhotoImage(pil.resize((disp_w, disp_h), resample))
        self.create_image(offset_x, offset_y, image=self._photo, anchor="nw", tags="image")
        self.tag_lower("image")
        self._display_rect = (offset_x, offset_y, disp_w, disp_h, scale)
        if self._selection_rect is not None or (self.start_pos and self.end_pos):
            self._draw_selection_rect()

    def _canvas_to_image_xy(self, x, y):
        if self._display_rect is None or self.image_size is None:
            return None
        ox, oy, dw, dh, scale = self._display_rect
        if not (ox <= x <= ox + dw and oy <= y <= oy + dh):
            return None
        h, w = self.image_size[:2]
        return min(max(int((x - ox) / scale), 0), w - 1), min(max(int((y - oy) / scale), 0), h - 1)

    def _clip_to_image_area(self, x, y):
        ox, oy, dw, dh, _ = self._display_rect
        return min(max(x, ox), ox + dw), min(max(y, oy), oy + dh)

    def _on_mouse_press(self, event):
        if not self._dialog_ref or self._display_rect is None:
            return
        self._selection_rect = None
        self.start_pos = self.end_pos = self._clip_to_image_area(event.x, event.y)
        self._draw_selection_rect()

    def _on_mouse_move(self, event):
        if self._dialog_ref and self.start_pos:
            self.end_pos = self._clip_to_image_area(event.x, event.y)
            self._draw_selection_rect()

    def _on_mouse_release(self, event):
        if not self._dialog_ref or not self.start_pos:
            return
        self.end_pos = self._clip_to_image_area(event.x, event.y)
        x0, y0 = self.start_pos
        x1, y1 = self.end_pos
        p0 = self._canvas_to_image_xy(min(x0, x1), min(y0, y1))
        p1 = self._canvas_to_image_xy(max(x0, x1), max(y0, y1))
        if p0 is None or p1 is None:
            return
        left, top = p0
        # Rectangle right/bottom are exclusive.
        right, bottom = min(p1[0] + 1, self.image_size[1]), min(p1[1] + 1, self.image_size[0])
        rect = {"left": left, "top": top, "right": right, "bottom": bottom,
                "x": left, "y": top, "width": right - left, "height": bottom - top}
        if rect["width"] > 0 and rect["height"] > 0:
            self._dialog_ref.set_params_from_rect(rect)
            self.set_selection_rect(left, top, right, bottom)

    def _draw_selection_rect(self):
        self._delete_selection_rect()
        if self._selection_rect is not None and self._display_rect is not None:
            ox, oy, _dw, _dh, scale = self._display_rect
            left, top, right, bottom = self._selection_rect
            self._rect_id = self.create_rectangle(
                ox + left * scale, oy + top * scale,
                ox + right * scale, oy + bottom * scale,
                outline="#48a8ff", width=2, dash=(5, 3), tags="selection",
            )
        elif self.start_pos and self.end_pos:
            self._rect_id = self.create_rectangle(*self.start_pos, *self.end_pos, outline="#48a8ff", width=2,
                                                  dash=(5, 3), tags="selection")

    def _delete_selection_rect(self):
        self.delete("selection")
        self._rect_id = None

    def _pan_press(self, event):
        self._pan_start = (event.x, event.y, self._pan[0], self._pan[1])

    def _pan_move(self, event):
        if self._pan_start:
            x, y, px, py = self._pan_start
            self._pan = [px + event.x - x, py + event.y - y]
            self._draw_image()

    def _mouse_wheel(self, event):
        self._zoom = min(max(self._zoom * (1.2 if event.delta > 0 else 1 / 1.2), 0.1), 16.0)
        self._draw_image()

    def _motion(self, event):
        if not self.coordinate_callback or self._cv_image is None:
            return
        point = self._canvas_to_image_xy(event.x, event.y)
        if point is None:
            self.coordinate_callback("")
            return
        x, y = point
        value = self._cv_image[y, x]
        value_text = str(value.tolist() if hasattr(value, "tolist") else value)
        self.coordinate_callback(f"x={x}, y={y}, pixel={value_text}, zoom={self._zoom:.2f}x")


class StepTypeDialog(tk.Toplevel):
    """Let the user choose the processing type when adding a flow step."""

    def __init__(self, master, step_types):
        super().__init__(master)
        self.title("画像処理を追加")
        self.result = None
        self.resizable(False, False)

        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="追加する画像処理を選択してください。").pack(anchor="w", pady=(0, 8))
        self.listbox = tk.Listbox(frame, height=min(max(len(step_types), 4), 12), width=36,
                                  exportselection=False)
        self.listbox.pack(fill="both", expand=True)
        for step_type in step_types:
            self.listbox.insert("end", step_type)
        if step_types:
            self.listbox.selection_set(0)
            self.listbox.activate(0)
        self.listbox.bind("<Double-Button-1>", lambda _event: self._accept())
        self.listbox.bind("<Return>", lambda _event: self._accept())

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="キャンセル", command=self.destroy).pack(side="right")
        ttk.Button(buttons, text="追加", command=self._accept).pack(side="right", padx=(0, 5))

        self.transient(master)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.listbox.focus_set()

    def _accept(self):
        selection = self.listbox.curselection()
        if selection:
            self.result = self.listbox.get(selection[0])
            self.destroy()

    @classmethod
    def choose(cls, master, step_types):
        dialog = cls(master, step_types)
        master.wait_window(dialog)
        return dialog.result


class ParamDialog(tk.Toplevel):
    RECT_PARAM_MAPPING = {
        "window_left": "left", "window_top": "top", "window_right": "right", "window_bottom": "bottom",
        "left": "left", "top": "top", "right": "right", "bottom": "bottom",
        "x": "x", "y": "y", "width": "width", "height": "height",
        "template_left": "left", "template_top": "top",
        "template_right": "right", "template_bottom": "bottom",
    }

    @staticmethod
    def enum_options(definition):
        """Return pairs of stored values and user-facing labels."""
        options = []
        for choice in definition.get("choices", []):
            if isinstance(choice, dict):
                value = str(choice.get("value", ""))
                label = str(choice.get("label", value))
            else:
                value = label = str(choice)
            options.append((value, label))
        return options

    def __init__(self, master, step_name: str, param_defs: dict, init_values: Optional[dict] = None,
                 on_ok: Optional[Callable[[dict], None]] = None,
                 on_apply: Optional[Callable[[dict], None]] = None,
                 on_cancel: Optional[Callable[[], None]] = None,
                 on_close: Optional[Callable[[], None]] = None,
                 on_select_region: Optional[Callable[[str, str], None]] = None):
        super().__init__(master)
        self.title(f"{step_name} パラメータ")
        self.inputs, self.param_defs = {}, param_defs
        self._on_ok_callback, self._on_apply_callback, self._on_cancel_callback = on_ok, on_apply, on_cancel
        self._on_close_callback = on_close
        self._on_select_region_callback = on_select_region
        self._closed = False
        form = ttk.Frame(self, padding=12)
        form.grid(sticky="nsew")
        form.columnconfigure(1, weight=1)
        start_row = 0
        if any(name in self.RECT_PARAM_MAPPING for name in param_defs):
            help_text = (
                "［領域選択］を押し、テンプレート画像をドラッグして領域を入力できます。"
                if "template_left" in param_defs
                else "画像をドラッグして検査窓を入力できます。"
            )
            ttk.Label(form, text=help_text, foreground="#315f91").grid(
                row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
            start_row = 1
        for offset, (name, definition) in enumerate(param_defs.items()):
            row = start_row + offset
            label = definition.get("label", name)
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)
            value = (init_values or {}).get(name, definition.get("default", ""))
            widget, item = self._create_input(form, name, definition, value)
            widget.grid(row=row, column=1, sticky="ew", pady=4)
            self.inputs[name] = item
        for name, definition in param_defs.items():
            source_name = definition.get("depends_on")
            if source_name and source_name in self.inputs:
                self.inputs[source_name]["var"].trace_add(
                    "write", lambda *_args, target=name: self._refresh_dependent_enum(target)
                )
                self._refresh_dependent_enum(name)
        buttons = ttk.Frame(form)
        buttons.grid(row=start_row + len(param_defs), column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="OK", command=self._ok).pack(side="left", padx=3)
        ttk.Button(buttons, text="適用", command=self._apply).pack(side="left", padx=3)
        ttk.Button(buttons, text="キャンセル", command=self._cancel).pack(side="left", padx=3)
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.transient(master)
        # Do not grab: the image canvas must keep receiving rectangle drags.

    def _create_input(self, parent, name, definition, value):
        ptype = definition.get("type", "str")
        label_to_value = {}
        if ptype == "bool":
            var = tk.BooleanVar(value=bool(value))
            widget = ttk.Checkbutton(parent, variable=var)
        elif ptype == "enum":
            options = self.enum_options(definition)
            value_to_label = {stored: label for stored, label in options}
            label_to_value = {label: stored for stored, label in options}
            var = tk.StringVar(value=value_to_label.get(str(value), str(value)))
            widget = ttk.Combobox(
                parent, textvariable=var,
                values=[label for _, label in options], state="readonly",
            )
        elif ptype == "file":
            var = tk.StringVar(value=str(value))
            widget = self._create_file_input(parent, name, definition, var)
        else:
            var = tk.StringVar(value=str(value))
            widget = ttk.Entry(parent, textvariable=var, width=34)
        return widget, {
            "widget": widget,
            "var": var,
            "type": ptype,
            "label_to_value": label_to_value,
        }

    def _create_file_input(self, parent, name, definition, variable):
        frame = ttk.Frame(parent)
        frame.columnconfigure(0, weight=1)
        ttk.Entry(frame, textvariable=variable, state="readonly").grid(
            row=0, column=0, sticky="ew"
        )
        ttk.Button(
            frame, text="参照...",
            command=lambda target=name: self._select_file(target),
        ).grid(row=0, column=1, padx=(5, 0))
        if definition.get("select_region"):
            ttk.Button(
                frame,
                text=definition.get("select_region_label", "領域選択"),
                command=lambda target=name: self._select_region(target),
            ).grid(row=0, column=2, padx=(5, 0))
        return frame

    def _select_file(self, name):
        definition = self.param_defs[name]
        current = Path(str(self.inputs[name]["var"].get())).expanduser()
        initial_directory = None
        if current.is_file():
            initial_directory = str(current.parent)
        elif current.parent.is_dir():
            initial_directory = str(current.parent)
        options = {
            "parent": self,
            "title": definition.get("dialog_title", "ファイルを選択してください"),
            "filetypes": definition.get("filetypes", [("すべて", "*.*")]),
        }
        if initial_directory:
            options["initialdir"] = initial_directory
        selected = filedialog.askopenfilename(**options)
        if selected:
            self.inputs[name]["var"].set(selected)
            if definition.get("select_region"):
                self._select_region(name)

    def _select_region(self, name):
        if self._on_select_region_callback:
            self._on_select_region_callback(name, str(self.inputs[name]["var"].get()))

    def _stored_value(self, name):
        item = self.inputs[name]
        displayed = str(item["var"].get())
        return item["label_to_value"].get(displayed, displayed)

    def _refresh_dependent_enum(self, name):
        definition = self.param_defs[name]
        source_value = self._stored_value(definition["depends_on"])
        choices = definition.get("choices_by_value", {}).get(source_value, [])
        options = self.enum_options({"choices": choices})
        item = self.inputs[name]
        current_value = self._stored_value(name)
        value_to_label = {stored: label for stored, label in options}
        item["label_to_value"] = {label: stored for stored, label in options}
        item["widget"].configure(values=[label for _, label in options])
        if current_value in value_to_label:
            item["var"].set(value_to_label[current_value])
        elif options:
            item["var"].set(options[0][1])
        else:
            item["var"].set("")

    def get_values(self):
        values = {}
        for name, item in self.inputs.items():
            raw, ptype = item["var"].get(), item["type"]
            if ptype == "int":
                value = int(raw)
            elif ptype == "float":
                value = float(raw)
            elif ptype == "bool":
                value = bool(raw)
            elif ptype == "enum":
                value = item["label_to_value"].get(str(raw), str(raw))
            else:
                value = str(raw)
            values[name] = value
        return values

    def set_params_from_rect(self, rect):
        for name, rect_key in self.RECT_PARAM_MAPPING.items():
            if name in self.inputs:
                self.inputs[name]["var"].set(rect[rect_key])

    def _read_values_or_show_error(self):
        try:
            return self.get_values()
        except (tk.TclError, ValueError) as exc:
            messagebox.showerror("入力エラー", f"パラメータ値を確認してください。\n{exc}", parent=self)
            return None

    def _ok(self):
        values = self._read_values_or_show_error()
        if values is not None:
            try:
                if self._on_ok_callback:
                    self._on_ok_callback(values)
            except (ValueError, tk.TclError) as exc:
                messagebox.showerror("入力エラー", str(exc), parent=self)
                return
            self._close()

    def _apply(self):
        values = self._read_values_or_show_error()
        if values is not None and self._on_apply_callback:
            try:
                self._on_apply_callback(values)
            except (ValueError, tk.TclError) as exc:
                messagebox.showerror("入力エラー", str(exc), parent=self)

    def _cancel(self):
        try:
            if self._on_cancel_callback:
                self._on_cancel_callback()
        finally:
            self._close()

    def _close(self):
        self.destroy()

    def destroy(self):
        """Destroy the window and notify its owner exactly once."""
        if self._closed:
            return
        self._closed = True
        try:
            if self._on_close_callback:
                self._on_close_callback()
        finally:
            super().destroy()
