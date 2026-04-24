"""Horizontal strip of saved-sample thumbnails for the active label."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, List, Optional

from PIL import Image, ImageTk

from . import theme as T
from .storage import Sample


class GalleryView(ttk.LabelFrame):
    def __init__(self, parent, *,
                 on_pick: Callable[[Sample], None],
                 on_delete: Callable[[Sample], None]):
        super().__init__(parent, text="Сэмплы")
        self.on_pick = on_pick
        self.on_delete = on_delete
        self._thumbs: List[ImageTk.PhotoImage] = []
        self._build()

    def _build(self) -> None:
        self.canvas = tk.Canvas(self, bg=T.PANEL, height=T.GALLERY_THUMB_PX + 20,
                                highlightthickness=0)
        self.bar = ttk.Scrollbar(self, orient="horizontal",
                                 command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=self.bar.set)
        self.canvas.pack(side="top", fill="x", padx=4, pady=(4, 0))
        self.bar.pack(side="bottom", fill="x", padx=4, pady=(0, 4))

        # horizontal wheel scrolling
        for seq in ("<MouseWheel>", "<Shift-MouseWheel>"):
            self.canvas.bind(seq, self._on_wheel)
        self.canvas.bind("<Button-4>", lambda e: self.canvas.xview_scroll(-1, "units"))
        self.canvas.bind("<Button-5>", lambda e: self.canvas.xview_scroll(1, "units"))

    def _on_wheel(self, e):
        d = getattr(e, "delta", 0)
        if not d:
            return
        self.canvas.xview_scroll(-1 if d > 0 else 1, "units")
        return "break"

    def set_samples(self, samples: List[Sample]) -> None:
        self.canvas.delete("all")
        self._thumbs.clear()
        px = T.GALLERY_THUMB_PX
        pad = 6
        x = pad
        for s in samples:
            try:
                img = Image.open(s.png_path).convert("L")
            except (FileNotFoundError, OSError):
                continue
            img = img.resize((px, px), Image.NEAREST)
            tkimg = ImageTk.PhotoImage(img)
            self._thumbs.append(tkimg)
            iid = self.canvas.create_image(x, pad, anchor="nw", image=tkimg,
                                           tags=("thumb", s.stamp))
            rid = self.canvas.create_rectangle(
                x - 1, pad - 1, x + px + 1, pad + px + 1,
                outline=T.BORDER, tags=("thumb", s.stamp))
            self.canvas.tag_bind(iid, "<Button-1>",
                                 lambda _e, s=s: self.on_pick(s))
            self.canvas.tag_bind(rid, "<Button-1>",
                                 lambda _e, s=s: self.on_pick(s))
            self.canvas.tag_bind(iid, "<Button-3>",
                                 lambda _e, s=s: self._confirm_delete(s))
            self.canvas.tag_bind(rid, "<Button-3>",
                                 lambda _e, s=s: self._confirm_delete(s))
            for iid2 in (iid, rid):
                self.canvas.tag_bind(iid2, "<Enter>",
                                     lambda _e: self.canvas.config(cursor="hand2"))
                self.canvas.tag_bind(iid2, "<Leave>",
                                     lambda _e: self.canvas.config(cursor=""))
            x += px + pad
        if not samples:
            self.canvas.create_text(
                10, (T.GALLERY_THUMB_PX + 20) // 2, anchor="w",
                fill=T.MUTED, font=("TkDefaultFont", 10),
                text="Сохранённых сэмплов пока нет — "
                     "нажми 💾 Сохранить (Ctrl/Cmd+S).")
        self.canvas.configure(scrollregion=(0, 0, max(x, 1),
                                            T.GALLERY_THUMB_PX + 20))

    def _confirm_delete(self, s: Sample) -> None:
        self.on_delete(s)
