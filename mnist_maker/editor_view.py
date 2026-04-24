"""Right pane: pixel editor for the current sample."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

import numpy as np
from PIL import Image, ImageTk

from . import theme as T


class EditorView(ttk.LabelFrame):
    """Canvas-based pixel painter backed by a numpy buffer."""

    def __init__(self, parent, *,
                 get_pixels: Callable[[], np.ndarray],
                 get_size: Callable[[], int],
                 get_brush: Callable[[], int],
                 get_radius: Callable[[], int],
                 on_stroke_begin: Callable[[], None],
                 on_change: Optional[Callable[[], None]] = None):
        super().__init__(parent, text="")
        self._get_pixels = get_pixels
        self._get_size = get_size
        self._get_brush = get_brush
        self._get_radius = get_radius
        self._on_stroke_begin = on_stroke_begin
        self._on_change = on_change

        self._painting = False
        self._last_cell: Optional[tuple] = None
        self._photo: Optional[ImageTk.PhotoImage] = None
        self._photo_id: Optional[int] = None
        self.cell = max(4, T.EDITOR_TARGET_PX // self._get_size())

        self._build()

    def _build(self) -> None:
        ed_px = self.cell * self._get_size()
        self.canvas = tk.Canvas(self, width=ed_px, height=ed_px,
                                bg=T.EDITOR_BG, highlightthickness=1,
                                highlightbackground=T.BORDER)
        self.canvas.pack(padx=6, pady=6)

        c = self.canvas
        c.bind("<ButtonPress-1>",   lambda e: self._paint(e, self._get_brush(), True))
        c.bind("<B1-Motion>",       lambda e: self._paint(e, self._get_brush()))
        c.bind("<ButtonRelease-1>", self._paint_end)
        c.bind("<ButtonPress-3>",   lambda e: self._paint(e, 0, True))
        c.bind("<B3-Motion>",       lambda e: self._paint(e, 0))
        c.bind("<ButtonRelease-3>", self._paint_end)
        self._update_title()

    # ---- public ----
    def refresh(self) -> None:
        n = self._get_size()
        self.cell = max(4, T.EDITOR_TARGET_PX // n)
        ed_px = n * self.cell
        self.canvas.config(width=ed_px, height=ed_px)
        pixels = self._get_pixels()
        img = Image.fromarray(pixels, mode="L").resize((ed_px, ed_px),
                                                       Image.NEAREST)
        self._photo = ImageTk.PhotoImage(img)
        if self._photo_id is None:
            self.canvas.delete("all")
            self._photo_id = self.canvas.create_image(
                0, 0, anchor="nw", image=self._photo, tags="photo")
            self._draw_grid()
        else:
            self.canvas.itemconfig(self._photo_id, image=self._photo)
        self._update_title()
        if self._on_change is not None:
            self._on_change()

    def reset_canvas(self) -> None:
        """Call after size change; fully rebuilds canvas items."""
        self._photo_id = None
        self.canvas.delete("all")
        self.refresh()

    # ---- internals ----
    def _update_title(self) -> None:
        n = self._get_size()
        self.configure(
            text=f"Редактор {n}×{n} · ЛКМ красит · ПКМ стирает · "
                 f"колесо — кисть")
        # bind wheel on label frame + canvas for brush size (handled by sidebar hook)

    def _draw_grid(self) -> None:
        self.canvas.delete("grid")
        n = self._get_size()
        c = self.cell
        if c < 6:
            return
        ed_px = n * c
        for i in range(1, n):
            self.canvas.create_line(i * c, 0, i * c, ed_px,
                                    fill=T.GRID_COLOR, tags="grid")
            self.canvas.create_line(0, i * c, ed_px, i * c,
                                    fill=T.GRID_COLOR, tags="grid")
        self.canvas.tag_raise("grid")

    def _paint(self, e, value: int, start: bool = False) -> None:
        if start:
            self._on_stroke_begin()
            self._painting = True
            self._last_cell = None
        if not self._painting:
            return
        n = self._get_size()
        c = self.cell
        x = int(e.x) // c
        y = int(e.y) // c
        if not (0 <= x < n and 0 <= y < n):
            return
        if self._last_cell == (x, y):
            return
        self._last_cell = (x, y)

        r = max(1, self._get_radius())
        pixels = self._get_pixels()
        # stamp a square kernel of radius r-1 around (x, y)
        rr = r - 1
        x0 = max(0, x - rr); x1 = min(n, x + rr + 1)
        y0 = max(0, y - rr); y1 = min(n, y + rr + 1)
        pixels[y0:y1, x0:x1] = value
        # fast overlay; the final photo is rebuilt on stroke_end
        self.canvas.create_rectangle(
            x0 * c, y0 * c, x1 * c, y1 * c,
            fill=self._hex(value), outline="", tags="paint_overlay")

    @staticmethod
    def _hex(v: int) -> str:
        v = max(0, min(255, int(v)))
        return f"#{v:02x}{v:02x}{v:02x}"

    def _paint_end(self, _e) -> None:
        if not self._painting:
            return
        self._painting = False
        self._last_cell = None
        self.canvas.delete("paint_overlay")
        self.refresh()
