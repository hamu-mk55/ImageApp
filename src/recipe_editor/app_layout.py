"""Tkinter layout construction for the recipe editor."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from recipe_editor.widgets import SelectableImageCanvas


class AppLayoutMixin:
    def _build_menu(self):
        menu = tk.Menu(self)
        file_menu = tk.Menu(menu, tearoff=False)
        file_menu.add_command(label="新規", command=self.new_recipe, accelerator="Ctrl+N")
        file_menu.add_command(label="モデルフォルダを開く...", command=self.load_model, accelerator="Ctrl+O")
        file_menu.add_command(label="モデルを保存", command=self.save_model, accelerator="Ctrl+S")
        file_menu.add_command(label="別フォルダへ保存...", command=lambda: self.save_model(save_as=True))
        file_menu.add_separator()
        file_menu.add_command(label="画像を開く...", command=self.load_image)
        file_menu.add_command(label="画像フォルダを開く...", command=self.load_image_folder)
        file_menu.add_separator()
        file_menu.add_command(label="終了", command=self._on_close)
        menu.add_cascade(label="ファイル", menu=file_menu)
        edit_menu = tk.Menu(menu, tearoff=False)
        edit_menu.add_command(label="元に戻す", command=self.undo, accelerator="Ctrl+Z")
        edit_menu.add_command(label="やり直す", command=self.redo, accelerator="Ctrl+Y")
        menu.add_cascade(label="編集", menu=edit_menu)
        self.run_menu = tk.Menu(menu, tearoff=False)
        self.run_menu.add_command(label="単一ステップ", command=self.run_single)
        self.run_menu.add_command(label="全実行", command=self.run_pipeline, accelerator="F5")
        menu.add_cascade(label="実行", menu=self.run_menu)
        self.config(menu=menu)
        self.bind_all("<Control-n>", lambda _e: self.new_recipe())
        self.bind_all("<Control-o>", lambda _e: self.load_model())
        self.bind_all("<Control-s>", lambda _e: self.save_model())
        self.bind_all("<Control-z>", lambda _e: self.undo())
        self.bind_all("<Control-y>", lambda _e: self.redo())
        self.bind_all("<F5>", lambda _e: self.run_pipeline())

    def _build_layout(self):
        top = ttk.Frame(self, padding=(8, 6))
        top.pack(fill="x")
        ttk.Button(top, text="画像を開く", command=self.load_image).pack(side="left")
        ttk.Button(top, text="画像フォルダを開く", command=self.load_image_folder).pack(side="left", padx=(5, 10))
        self.previous_image_button = ttk.Button(top, text="前へ", command=self.previous_image)
        self.previous_image_button.pack(side="left")
        self.image_number_var = tk.StringVar()
        self.image_number_entry = ttk.Entry(top, textvariable=self.image_number_var, width=5, justify="right")
        self.image_number_entry.pack(side="left", padx=(4, 2))
        self.image_number_entry.bind("<Return>", self.go_to_image_number)
        self.image_count_var = tk.StringVar()
        ttk.Label(top, textvariable=self.image_count_var).pack(side="left", padx=(0, 4))
        self.next_image_button = ttk.Button(top, text="次へ", command=self.next_image)
        self.next_image_button.pack(side="left")
        self.auto_run_on_navigation_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            top,
            text="画像切替時に全実行",
            variable=self.auto_run_on_navigation_var,
        ).pack(side="left", padx=(8, 4))
        self.top_run_button = ttk.Button(top, text="全実行", command=self.run_pipeline)
        self.top_run_button.pack(side="left", padx=5)
        self.batch_run_button = ttk.Button(
            top, text="フォルダ一括実行＋結果出力", command=self.run_folder_and_export
        )
        self.batch_run_button.pack(side="left", padx=(0, 5))
        ttk.Separator(top, orient="vertical").pack(side="left", fill="y", padx=10)
        ttk.Label(top, text="表示:").pack(side="left")
        self.view_var = tk.StringVar(value="原画像")
        self.view_combo = ttk.Combobox(
            top,
            textvariable=self.view_var,
            state="readonly",
            width=12,
            values=["原画像", "入力", "出力", "確認画像"],
        )
        self.view_combo.pack(side="left", padx=4)
        self.view_combo.bind("<<ComboboxSelected>>", lambda _e: self._show_selected_view())
        ttk.Button(top, text="－", width=3, command=self.image_canvas_zoom_out).pack(side="right")
        ttk.Button(top, text="＋", width=3, command=self.image_canvas_zoom_in).pack(side="right", padx=3)
        ttk.Button(top, text="フィット", command=self.image_canvas_fit).pack(side="right")

        panes = ttk.Panedwindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        left = ttk.Frame(panes, width=330)
        center = ttk.Frame(panes)
        right = ttk.Frame(panes, width=340)
        panes.add(left, weight=0)
        panes.add(center, weight=1)
        panes.add(right, weight=0)
        self._build_flow_pane(left)
        self.image_canvas = SelectableImageCanvas(center, coordinate_callback=self._set_coordinate)
        self.image_canvas.pack(fill="both", expand=True)
        self.coordinate_var = tk.StringVar()
        ttk.Label(center, textvariable=self.coordinate_var, anchor="w").pack(fill="x", pady=(3, 0))
        self._build_detail_pane(right)

        bottom = ttk.Frame(self, padding=(8, 0, 8, 8))
        bottom.pack(fill="x")
        self.status_var = tk.StringVar(value="画像を開き、処理ステップを追加してください。")
        ttk.Label(bottom, textvariable=self.status_var, anchor="w").pack(side="left", fill="x", expand=True)

    def image_canvas_zoom_out(self):
        self.image_canvas.zoom_out()

    def image_canvas_zoom_in(self):
        self.image_canvas.zoom_in()

    def image_canvas_fit(self):
        self.image_canvas.fit_image()

    def _build_flow_pane(self, parent):
        ttk.Label(parent, text="処理フロー", font=("TkDefaultFont", 11, "bold")).pack(anchor="w", pady=(2, 5))
        self.flow_tree = ttk.Treeview(parent, columns=("enabled", "name", "status"), show="headings", selectmode="browse")
        self.flow_tree.heading("enabled", text="有効")
        self.flow_tree.heading("name", text="ステップ")
        self.flow_tree.heading("status", text="結果")
        self.flow_tree.column("enabled", width=42, anchor="center", stretch=False)
        self.flow_tree.column("name", width=185)
        self.flow_tree.column("status", width=65, anchor="center", stretch=False)
        self.flow_tree.pack(fill="both", expand=True)
        self.flow_tree.bind("<<TreeviewSelect>>", self._on_select)
        buttons = ttk.Frame(parent)
        buttons.pack(fill="x", pady=5)
        for index in range(3):
            buttons.columnconfigure(index, weight=1)
        ttk.Button(buttons, text="追加", command=self.add_step).grid(row=0, column=0, sticky="ew", padx=1)
        ttk.Button(buttons, text="複製", command=self.duplicate_step).grid(row=0, column=1, sticky="ew", padx=1)
        ttk.Button(buttons, text="削除", command=self.remove_selected_step).grid(row=0, column=2, sticky="ew", padx=1)
        ttk.Button(buttons, text="有効切替", command=self.toggle_step).grid(row=1, column=0, sticky="ew", padx=1, pady=3)
        ttk.Button(buttons, text="↑", command=lambda: self.move_step(-1)).grid(row=1, column=1, sticky="ew", padx=1, pady=3)
        ttk.Button(buttons, text="↓", command=lambda: self.move_step(1)).grid(row=1, column=2, sticky="ew", padx=1, pady=3)

    def _build_detail_pane(self, parent):
        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True)
        settings = ttk.Frame(notebook, padding=8)
        results = ttk.Frame(notebook, padding=8)
        notebook.add(settings, text="パラメータ")
        notebook.add(results, text="結果")
        settings.columnconfigure(1, weight=1)
        self.name_var = tk.StringVar()
        self.enabled_var = tk.BooleanVar()
        self.source_var = tk.StringVar(value="previous")
        self.source_display_to_value = {}
        self.source_value_to_display = {}
        ttk.Label(settings, text="表示名").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(settings, textvariable=self.name_var).grid(row=0, column=1, sticky="ew", pady=4)
        ttk.Label(settings, text="有効").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Checkbutton(settings, variable=self.enabled_var).grid(row=1, column=1, sticky="w", pady=4)
        ttk.Label(settings, text="入力画像").grid(row=2, column=0, sticky="w", pady=4)
        self.source_combo = ttk.Combobox(settings, textvariable=self.source_var, state="readonly")
        self.source_combo.grid(row=2, column=1, sticky="ew", pady=4)
        ttk.Button(settings, text="基本設定を適用", command=self.apply_basic_settings).grid(row=3, column=0, columnspan=2, sticky="ew", pady=(8, 3))
        ttk.Button(settings, text="処理パラメータを編集", command=self.edit_selected_step).grid(row=4, column=0, columnspan=2, sticky="ew")
        ttk.Separator(settings).grid(row=5, column=0, columnspan=2, sticky="ew", pady=10)
        self.param_text = tk.Text(settings, height=15, width=38, state="disabled", font=("Consolas", 9))
        self.param_text.grid(row=6, column=0, columnspan=2, sticky="nsew")
        settings.rowconfigure(6, weight=1)

        self.result_tree = ttk.Treeview(
            results,
            columns=("enabled", "key", "value"),
            show="headings",
            selectmode="extended",
        )
        self.result_tree.heading("enabled", text="出力")
        self.result_tree.heading("key", text="項目")
        self.result_tree.heading("value", text="値")
        self.result_tree.column("enabled", width=45, anchor="center", stretch=False)
        self.result_tree.column("key", width=120)
        self.result_tree.column("value", width=145)
        self.result_tree.pack(fill="both", expand=True)
        self.result_tree.bind(
            "<Double-Button-1>", lambda _event: self.toggle_result_export()
        )
        ttk.Button(
            results, text="出力切替", command=self.toggle_result_export
        ).pack(fill="x", pady=(8, 0))
