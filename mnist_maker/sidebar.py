"""Right sidebar: preview, brush, contrast/threshold, labels, save."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

import numpy as np
from PIL import Image, ImageTk

from . import theme as T


class SideBar(ttk.Frame):
    def __init__(self, parent, *,
                 brush_var: tk.IntVar,
                 radius_var: tk.IntVar,
                 contrast_var: tk.DoubleVar,
                 threshold_var: tk.IntVar,
                 label_var: tk.StringVar,
                 on_brush_change: Callable[[int], None],
                 on_contrast: Callable[[float], None],
                 on_contrast_reset: Callable[[], None],
                 on_threshold: Callable[[int], None],
                 on_threshold_reset: Callable[[], None],
                 on_autocrop: Callable[[], None],
                 on_add_label: Callable[[], None],
                 on_refresh_labels: Callable[[], None],
                 on_save: Callable[[], None]):
        super().__init__(parent)
        self.brush_var = brush_var
        self.radius_var = radius_var
        self.contrast_var = contrast_var
        self.threshold_var = threshold_var
        self.label_var = label_var
        self._preview_tk: Optional[ImageTk.PhotoImage] = None

        # store callbacks
        self._on_brush_change = on_brush_change
        self._on_contrast = on_contrast
        self._on_contrast_reset = on_contrast_reset
        self._on_threshold = on_threshold
        self._on_threshold_reset = on_threshold_reset
        self._on_autocrop = on_autocrop
        self._on_add_label = on_add_label
        self._on_refresh_labels = on_refresh_labels
        self._on_save = on_save

        self._build()

    # ---- public ----
    def set_preview(self, pixels: Optional[np.ndarray]) -> None:
        if pixels is None:
            self.preview_canvas.delete("all")
            self.preview_canvas.create_text(
                T.LIVE_PREVIEW_PX // 2, T.LIVE_PREVIEW_PX // 2,
                text="нет выделения", fill=T.MUTED)
            return
        img = Image.fromarray(pixels, mode="L").resize(
            (T.LIVE_PREVIEW_PX, T.LIVE_PREVIEW_PX), Image.NEAREST)
        self._preview_tk = ImageTk.PhotoImage(img)
        self.preview_canvas.delete("all")
        self.preview_canvas.create_image(0, 0, anchor="nw",
                                         image=self._preview_tk)

    def set_labels(self, labels, counts) -> None:
        shown = [f"{lbl}  ({counts.get(lbl, 0)})" for lbl in labels]
        self._label_map = dict(zip(shown, labels))
        self.label_combo["values"] = shown
        # preserve current selection
        current = self.label_var.get()
        if current in labels:
            idx = labels.index(current)
            self.label_combo.current(idx)
        elif shown:
            self.label_combo.current(0)
            self.label_var.set(labels[0])

    def current_label(self) -> str:
        # label_var holds canonical name; widget text may include count suffix
        txt = self.label_combo.get()
        return self._label_map.get(txt, self.label_var.get()).strip()

    def set_brush_swatch(self, value: int) -> None:
        self.swatch.config(text=str(value), bg=T.gray_hex(value),
                           fg="#000" if value > 127 else "#fff")

    # ---- layout ----
    def _build(self) -> None:
        # --- live preview ---
        prev = ttk.LabelFrame(self, text="Предпросмотр выделения")
        prev.pack(fill="x")
        self.preview_canvas = tk.Canvas(
            prev, width=T.LIVE_PREVIEW_PX, height=T.LIVE_PREVIEW_PX,
            bg=T.EDITOR_BG, highlightthickness=1,
            highlightbackground=T.BORDER)
        self.preview_canvas.pack(padx=6, pady=6)
        self.set_preview(None)

        # --- brush ---
        brush = ttk.LabelFrame(self, text="Кисть")
        brush.pack(fill="x", pady=(8, 0))
        row1 = ttk.Frame(brush); row1.pack(fill="x", padx=6, pady=(4, 2))
        self.swatch = tk.Label(row1, width=4,
                               text=str(self.brush_var.get()),
                               bg=T.gray_hex(self.brush_var.get()),
                               fg="#000" if self.brush_var.get() > 127 else "#fff")
        self.swatch.pack(side="left")
        scale = ttk.Scale(row1, from_=0, to=255, orient="horizontal",
                          variable=self.brush_var,
                          command=lambda v: self._on_brush_change(int(float(v))))
        scale.pack(side="left", fill="x", expand=True, padx=8)

        row2 = ttk.Frame(brush); row2.pack(fill="x", padx=6, pady=(0, 4))
        ttk.Label(row2, text="Радиус:").pack(side="left")
        for r in (1, 2, 3):
            ttk.Radiobutton(row2, text=str(r), value=r,
                            variable=self.radius_var).pack(side="left", padx=2)

        # quick brush presets
        row3 = ttk.Frame(brush); row3.pack(fill="x", padx=6, pady=(0, 4))
        ttk.Label(row3, text="Быстро:").pack(side="left")
        for name, val in (("⚫ 0", 0), ("50%", 128), ("⚪ 255", 255)):
            ttk.Button(row3, text=name, style="Tool.TButton",
                       command=lambda v=val: (self.brush_var.set(v),
                                              self._on_brush_change(v))
                       ).pack(side="left", padx=1)

        # --- contrast ---
        c_box = ttk.LabelFrame(self, text="Контраст")
        c_box.pack(fill="x", pady=(6, 0))
        cf = ttk.Frame(c_box); cf.pack(fill="x", padx=6, pady=4)
        ttk.Scale(cf, from_=0.0, to=3.0, orient="horizontal",
                  variable=self.contrast_var,
                  command=lambda v: self._on_contrast(float(v))
                  ).pack(side="left", fill="x", expand=True)
        ttk.Button(cf, text="↺", width=3, style="Tool.TButton",
                   command=self._on_contrast_reset
                   ).pack(side="left", padx=(6, 0))

        # --- threshold ---
        t_box = ttk.LabelFrame(self, text="Порог")
        t_box.pack(fill="x", pady=(6, 0))
        tf = ttk.Frame(t_box); tf.pack(fill="x", padx=6, pady=4)
        ttk.Scale(tf, from_=0, to=255, orient="horizontal",
                  variable=self.threshold_var,
                  command=lambda v: self._on_threshold(int(float(v)))
                  ).pack(side="left", fill="x", expand=True)
        ttk.Button(tf, text="↺", width=3, style="Tool.TButton",
                   command=self._on_threshold_reset
                   ).pack(side="left", padx=(6, 0))

        # --- alignment ---
        a_box = ttk.Frame(self)
        a_box.pack(fill="x", pady=(8, 0))
        ttk.Button(a_box, text="🎯  Центрировать по контенту",
                   command=self._on_autocrop).pack(fill="x")

        # --- labels ---
        lbl_box = ttk.LabelFrame(self, text="Лейбл")
        lbl_box.pack(fill="x", pady=(8, 0))
        self.label_combo = ttk.Combobox(lbl_box, textvariable=self.label_var,
                                        state="readonly")
        self.label_combo.pack(fill="x", padx=6, pady=(4, 2))
        self._label_map = {}
        self.label_combo.bind(
            "<<ComboboxSelected>>",
            lambda _e: self.label_var.set(self.current_label()))
        row = ttk.Frame(lbl_box); row.pack(fill="x", padx=6, pady=(0, 4))
        ttk.Button(row, text="+ новый", command=self._on_add_label
                   ).pack(side="left")
        ttk.Button(row, text="↻", width=3, style="Tool.TButton",
                   command=self._on_refresh_labels
                   ).pack(side="left", padx=4)

        hint = ttk.Label(lbl_box, style="Muted.TLabel",
                         text="Цифры 0–9 — быстрый выбор лейбла",
                         font=("TkDefaultFont", 9))
        hint.pack(fill="x", padx=6, pady=(0, 4))

        # --- save ---
        save = ttk.Button(self, text="💾  Сохранить  (Ctrl/Cmd+S)",
                          style="Accent.TButton", command=self._on_save)
        save.pack(fill="x", pady=(10, 0), ipady=4)
