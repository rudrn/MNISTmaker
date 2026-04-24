"""Top toolbar: two-row ribbon with the main actions."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable


class Toolbar(ttk.Frame):
    def __init__(self, parent, *,
                 free_shape_var: tk.BooleanVar,
                 size_var: tk.IntVar,
                 size_min: int, size_max: int,
                 on_open: Callable[[], None],
                 on_paste: Callable[[], None],
                 on_apply: Callable[[], None],
                 on_apply_full: Callable[[], None],
                 on_undo: Callable[[], None],
                 on_redo: Callable[[], None],
                 on_zoom_in: Callable[[], None],
                 on_zoom_out: Callable[[], None],
                 on_zoom_fit: Callable[[], None],
                 on_zoom_100: Callable[[], None],
                 on_free_shape: Callable[[], None],
                 on_size_change: Callable[[], None],
                 on_clear: Callable[[], None],
                 on_invert: Callable[[], None],
                 on_binarize: Callable[[], None]):
        super().__init__(parent)
        self.free_shape_var = free_shape_var
        self.size_var = size_var

        # row 1 ---------------------------------------------------------
        r1 = ttk.Frame(self); r1.pack(fill="x")
        ttk.Button(r1, text="📁  Открыть", command=on_open).pack(side="left")
        ttk.Button(r1, text="📋  Вставить", command=on_paste
                   ).pack(side="left", padx=4)
        ttk.Separator(r1, orient="vertical").pack(side="left", fill="y", padx=6)

        ttk.Button(r1, text="✂  Применить выделение  (Enter)",
                   style="Accent.TButton", command=on_apply).pack(side="left")
        ttk.Button(r1, text="Всё изображение", command=on_apply_full
                   ).pack(side="left", padx=4)

        ttk.Separator(r1, orient="vertical").pack(side="left", fill="y", padx=6)

        self.undo_btn = ttk.Button(r1, text="◀  Undo", command=on_undo)
        self.undo_btn.pack(side="left")
        self.redo_btn = ttk.Button(r1, text="Redo  ▶", command=on_redo)
        self.redo_btn.pack(side="left", padx=4)

        # row 2 ---------------------------------------------------------
        r2 = ttk.Frame(self); r2.pack(fill="x", pady=(6, 0))

        ttk.Label(r2, text="Зум:").pack(side="left")
        ttk.Button(r2, text="−", width=2, style="Tool.TButton",
                   command=on_zoom_out).pack(side="left")
        self.zoom_label = ttk.Label(r2, text="100%", width=6, anchor="center")
        self.zoom_label.pack(side="left")
        ttk.Button(r2, text="+", width=2, style="Tool.TButton",
                   command=on_zoom_in).pack(side="left")
        ttk.Button(r2, text="Fit", width=4, style="Tool.TButton",
                   command=on_zoom_fit).pack(side="left", padx=(4, 0))
        ttk.Button(r2, text="1:1", width=4, style="Tool.TButton",
                   command=on_zoom_100).pack(side="left", padx=(2, 0))

        ttk.Separator(r2, orient="vertical").pack(side="left", fill="y", padx=8)

        ttk.Checkbutton(r2, text="Свободная форма рамки",
                        variable=self.free_shape_var,
                        command=on_free_shape).pack(side="left")

        ttk.Separator(r2, orient="vertical").pack(side="left", fill="y", padx=8)

        ttk.Label(r2, text="Размер:").pack(side="left")
        spin = ttk.Spinbox(r2, from_=size_min, to=size_max, width=5,
                           textvariable=self.size_var, command=on_size_change)
        spin.pack(side="left", padx=(4, 0))
        spin.bind("<Return>", lambda e: on_size_change())
        spin.bind("<FocusOut>", lambda e: on_size_change())

        ttk.Separator(r2, orient="vertical").pack(side="left", fill="y", padx=8)

        ttk.Button(r2, text="Очистить", command=on_clear).pack(side="left")
        ttk.Button(r2, text="Инвертировать", command=on_invert
                   ).pack(side="left", padx=4)
        ttk.Button(r2, text="Бинаризовать", command=on_binarize
                   ).pack(side="left")

    def set_undo(self, can_undo: bool, can_redo: bool) -> None:
        self.undo_btn.state(["!disabled"] if can_undo else ["disabled"])
        self.redo_btn.state(["!disabled"] if can_redo else ["disabled"])

    def set_zoom(self, user_zoom: float) -> None:
        self.zoom_label.config(text=f"{int(round(user_zoom * 100))}%")
