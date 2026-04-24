"""Left pane: zoomable source image with rectangle selection."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional, Tuple

from PIL import Image, ImageTk

from . import theme as T

BBox = Tuple[float, float, float, float]


class SourceView(ttk.Frame):
    """Canvas host for the source image plus a resizable selection rect.

    Mouse:
      - wheel / shift-wheel → zoom around cursor (shift = faster)
      - LMB inside selection → move
      - LMB on corner → resize (keeps square unless free_shape_var)
      - LMB outside → resize from farthest corner
    """

    def __init__(self, parent, free_shape_var: tk.BooleanVar, *,
                 on_selection_change: Optional[Callable[[Optional[BBox]],
                                                        None]] = None,
                 on_zoom_change: Optional[Callable[[float], None]] = None,
                 on_apply: Optional[Callable[[], None]] = None):
        super().__init__(parent)
        self.free_shape_var = free_shape_var
        self.on_selection_change = on_selection_change
        self.on_zoom_change = on_zoom_change
        self.on_apply = on_apply

        self.src_image: Optional[Image.Image] = None
        self.base_scale = 1.0
        self.user_zoom = 1.0
        self.view_scale = 1.0
        self._preview_tk: Optional[ImageTk.PhotoImage] = None
        self._preview_job: Optional[str] = None

        self.sel_bbox: Optional[BBox] = None
        self._drag_mode: Optional[str] = None
        self._drag_anchor: Optional[Tuple[float, float]] = None
        self._drag_offset: Tuple[float, float] = (0.0, 0.0)

        self._build()

    # ---- layout ----
    def _build(self) -> None:
        hint = ttk.Label(
            self, style="Muted.TLabel",
            text="Исходник · колесо — зум · ЛКМ внутри — двигать · "
                 "углы/снаружи — ресайз · стрелки — 1px · двойной клик — применить")
        hint.pack(fill="x", pady=(0, 4))

        wrap = ttk.Frame(self)
        wrap.pack(fill="both", expand=True)
        self.hbar = ttk.Scrollbar(wrap, orient="horizontal",
                                  command=self._on_xscroll)
        self.vbar = ttk.Scrollbar(wrap, orient="vertical",
                                  command=self._on_yscroll)
        self.canvas = tk.Canvas(
            wrap, bg=T.CANVAS_BG,
            width=T.EDITOR_TARGET_PX, height=T.EDITOR_TARGET_PX,
            highlightthickness=0, cursor="crosshair",
            xscrollcommand=self.hbar.set, yscrollcommand=self.vbar.set)
        self.vbar.pack(side="right", fill="y")
        self.hbar.pack(side="bottom", fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)

        c = self.canvas
        c.bind("<ButtonPress-1>", self._on_down)
        c.bind("<B1-Motion>", self._on_drag)
        c.bind("<ButtonRelease-1>", self._on_up)
        c.bind("<Double-Button-1>", self._on_double)
        c.bind("<Motion>", self._on_hover)
        c.bind("<MouseWheel>", self._on_wheel)
        c.bind("<Shift-MouseWheel>", self._on_wheel)
        c.bind("<Button-4>", self._on_wheel)
        c.bind("<Button-5>", self._on_wheel)
        c.bind("<Configure>", lambda e: self._schedule_rebuild())
        c.bind("<Button-1>", lambda e: c.focus_set(), add="+")

    # ---- image ----
    def set_image(self, img: Image.Image) -> None:
        self.src_image = img
        w, h = img.size
        self.base_scale = min(T.PREVIEW_FIT_PX / w, T.PREVIEW_FIT_PX / h, 1.0)
        self.user_zoom = 1.0
        side = min(w, h)
        x0 = (w - side) / 2
        y0 = (h - side) / 2
        self.sel_bbox = (x0, y0, x0 + side, y0 + side)
        self.canvas.xview_moveto(0.0)
        self.canvas.yview_moveto(0.0)
        self._apply_scale()
        self._schedule_rebuild()
        self._emit_selection()

    # ---- zoom ----
    def _apply_scale(self) -> None:
        if self.src_image is None:
            return
        self.view_scale = self.base_scale * self.user_zoom
        w, h = self.src_image.size
        pw = max(1, int(round(w * self.view_scale)))
        ph = max(1, int(round(h * self.view_scale)))
        self.canvas.config(scrollregion=(0, 0, pw, ph))
        if self.on_zoom_change is not None:
            self.on_zoom_change(self.user_zoom)
        self._redraw_selection()

    def zoom_mul(self, factor: float,
                 pivot: Optional[Tuple[int, int]] = None) -> None:
        if self.src_image is None:
            return
        old = self.user_zoom
        new = max(T.MIN_ZOOM, min(T.MAX_ZOOM, old * factor))
        if abs(new - old) < 1e-6:
            return
        old_cx = old_cy = 0.0
        if pivot is not None:
            wx, wy = pivot
            old_cx = self.canvas.canvasx(wx)
            old_cy = self.canvas.canvasy(wy)
        self.user_zoom = new
        self._apply_scale()
        if pivot is not None:
            wx, wy = pivot
            ratio = new / old
            new_cx = old_cx * ratio
            new_cy = old_cy * ratio
            w, h = self.src_image.size
            sw = max(1, int(round(w * self.view_scale)))
            sh = max(1, int(round(h * self.view_scale)))
            self.canvas.xview_moveto(max(0.0, (new_cx - wx) / sw))
            self.canvas.yview_moveto(max(0.0, (new_cy - wy) / sh))
        self._schedule_rebuild()

    def zoom_fit(self) -> None:
        if self.src_image is None:
            return
        self.user_zoom = 1.0
        self._apply_scale()
        self._schedule_rebuild()

    def zoom_100(self) -> None:
        if self.src_image is None:
            return
        self.user_zoom = 1.0 / self.base_scale if self.base_scale > 0 else 1.0
        self.user_zoom = max(T.MIN_ZOOM, min(T.MAX_ZOOM, self.user_zoom))
        self._apply_scale()
        self._schedule_rebuild()

    def _on_wheel(self, e):
        if self.src_image is None:
            return "break"
        num = getattr(e, "num", None)
        if num == 4:
            step = 1
        elif num == 5:
            step = -1
        else:
            d = getattr(e, "delta", 0)
            if not d:
                return "break"
            step = 1 if d > 0 else -1
        shift = bool(getattr(e, "state", 0) & 0x0001)
        f = (T.WHEEL_FAST if shift else T.WHEEL_STEP)
        factor = f if step > 0 else 1.0 / f
        self.zoom_mul(factor, pivot=(e.x, e.y))
        return "break"

    # ---- throttled preview ----
    def _on_xscroll(self, *args):
        self.canvas.xview(*args)
        self._schedule_rebuild()

    def _on_yscroll(self, *args):
        self.canvas.yview(*args)
        self._schedule_rebuild()

    def _schedule_rebuild(self) -> None:
        if self._preview_job is not None:
            return
        self._preview_job = self.after(T.REBUILD_DELAY_MS, self._do_rebuild)

    def _do_rebuild(self) -> None:
        self._preview_job = None
        self._rebuild_tile()

    def _rebuild_tile(self) -> None:
        if self.src_image is None:
            return
        c = self.canvas
        cw = max(1, c.winfo_width())
        ch = max(1, c.winfo_height())
        vx0 = c.canvasx(0)
        vy0 = c.canvasy(0)
        vx1 = vx0 + cw
        vy1 = vy0 + ch
        s = self.view_scale
        w, h = self.src_image.size
        sx0 = max(0, int((vx0 - T.VIEWPORT_MARGIN) / s))
        sy0 = max(0, int((vy0 - T.VIEWPORT_MARGIN) / s))
        sx1 = min(w, int((vx1 + T.VIEWPORT_MARGIN) / s) + 1)
        sy1 = min(h, int((vy1 + T.VIEWPORT_MARGIN) / s) + 1)
        if sx1 <= sx0 or sy1 <= sy0:
            c.delete("bg")
            self._preview_tk = None
            return
        tile = self.src_image.crop((sx0, sy0, sx1, sy1))
        tw = max(1, int(round((sx1 - sx0) * s)))
        th = max(1, int(round((sy1 - sy0) * s)))
        resample = Image.BILINEAR if s < 1.0 else Image.NEAREST
        tile_r = tile.resize((tw, th), resample)
        self._preview_tk = ImageTk.PhotoImage(tile_r)
        ox, oy = sx0 * s, sy0 * s
        c.delete("bg")
        c.create_image(ox, oy, anchor="nw", image=self._preview_tk, tags="bg")
        c.tag_raise("sel")
        self._redraw_selection()

    # ---- selection ----
    def _canvas_to_src(self, e) -> Tuple[float, float]:
        cx = self.canvas.canvasx(e.x)
        cy = self.canvas.canvasy(e.y)
        s = self.view_scale if self.view_scale > 0 else 1.0
        return cx / s, cy / s

    def _clamp_src(self, x: float, y: float) -> Tuple[float, float]:
        assert self.src_image is not None
        w, h = self.src_image.size
        return max(0.0, min(float(w), x)), max(0.0, min(float(h), y))

    def _redraw_selection(self) -> None:
        c = self.canvas
        c.delete("sel")
        if self.sel_bbox is None or self.src_image is None:
            return
        x0, y0, x1, y1 = self.sel_bbox
        s = self.view_scale
        cx0, cy0, cx1, cy1 = x0 * s, y0 * s, x1 * s, y1 * s
        c.create_rectangle(cx0, cy0, cx1, cy1, outline=T.SEL_COLOR, width=2,
                           dash=(4, 3), tags="sel")
        c.create_rectangle(cx0, cy0, cx1, cy1, outline="", fill=T.SEL_COLOR,
                           stipple="gray12", tags="sel")
        hs = T.HANDLE_SIZE / 2
        for hx, hy in ((cx0, cy0), (cx1, cy0), (cx0, cy1), (cx1, cy1)):
            c.create_rectangle(hx - hs, hy - hs, hx + hs, hy + hs,
                               outline=T.SEL_COLOR, fill="#111", width=1,
                               tags=("sel", "handle"))

    def _hit_mode(self, sx: float, sy: float):
        if self.sel_bbox is None:
            return "new"
        x0, y0, x1, y1 = self.sel_bbox
        tol = T.HANDLE_SIZE / max(self.view_scale, 0.01)
        corners = [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]
        for i, (cx, cy) in enumerate(corners):
            if abs(sx - cx) <= tol and abs(sy - cy) <= tol:
                return ("corner", i)
        if x0 <= sx <= x1 and y0 <= sy <= y1:
            return "move"
        return "outside"

    def _on_hover(self, e) -> None:
        if self.src_image is None:
            self.canvas.config(cursor="arrow")
            return
        sx, sy = self._canvas_to_src(e)
        mode = self._hit_mode(sx, sy)
        cursors = ("top_left_corner", "top_right_corner",
                   "bottom_left_corner", "bottom_right_corner")
        if isinstance(mode, tuple) and mode[0] == "corner":
            try:
                self.canvas.config(cursor=cursors[mode[1]])
            except tk.TclError:
                self.canvas.config(cursor="fleur")
        elif mode == "move":
            self.canvas.config(cursor="fleur")
        else:
            self.canvas.config(cursor="crosshair")

    def _on_down(self, e) -> None:
        if self.src_image is None:
            return
        sx, sy = self._canvas_to_src(e)
        sx, sy = self._clamp_src(sx, sy)
        if self.sel_bbox is None:
            self.sel_bbox = (sx, sy, sx, sy)
            self._drag_anchor = (sx, sy)
            self._drag_mode = "resize"
            self._redraw_selection()
            return
        mode = self._hit_mode(sx, sy)
        x0, y0, x1, y1 = self.sel_bbox
        if isinstance(mode, tuple) and mode[0] == "corner":
            opp = [(x1, y1), (x0, y1), (x1, y0), (x0, y0)][mode[1]]
            self._drag_anchor = opp
            self._drag_mode = "resize"
        elif mode == "move":
            self._drag_offset = (sx - x0, sy - y0)
            self._drag_mode = "move"
        else:
            corners = [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]
            self._drag_anchor = max(
                corners, key=lambda c: (c[0] - sx) ** 2 + (c[1] - sy) ** 2)
            self._drag_mode = "resize"

    def _on_drag(self, e) -> None:
        if self._drag_mode is None or self.src_image is None:
            return
        ex, ey = self._canvas_to_src(e)
        ex, ey = self._clamp_src(ex, ey)
        if self._drag_mode == "move":
            self._move_to(ex, ey)
        else:
            self._resize_to(ex, ey)
        self._emit_selection()

    def _on_up(self, _e) -> None:
        self._drag_mode = None
        self._drag_anchor = None

    def _on_double(self, _e) -> None:
        if self.on_apply is not None and self.sel_bbox is not None:
            self.on_apply()

    def _move_to(self, sx: float, sy: float) -> None:
        assert self.sel_bbox is not None and self.src_image is not None
        ox, oy = self._drag_offset
        x0, y0, x1, y1 = self.sel_bbox
        sw, sh = x1 - x0, y1 - y0
        w, h = self.src_image.size
        nx0 = max(0.0, min(w - sw, sx - ox))
        ny0 = max(0.0, min(h - sh, sy - oy))
        self.sel_bbox = (nx0, ny0, nx0 + sw, ny0 + sh)
        self._redraw_selection()

    def _resize_to(self, ex: float, ey: float) -> None:
        assert self._drag_anchor is not None and self.src_image is not None
        ax, ay = self._drag_anchor
        w, h = self.src_image.size
        if not self.free_shape_var.get():
            dx, dy = ex - ax, ey - ay
            side = min(abs(dx), abs(dy))
            side = min(side, ax if dx < 0 else (w - ax))
            side = min(side, ay if dy < 0 else (h - ay))
            side = max(0.0, side)
            x0 = ax - side if dx < 0 else ax
            x1 = ax if dx < 0 else ax + side
            y0 = ay - side if dy < 0 else ay
            y1 = ay if dy < 0 else ay + side
        else:
            x0, y0 = min(ax, ex), min(ay, ey)
            x1, y1 = max(ax, ex), max(ay, ey)
        self.sel_bbox = (x0, y0, x1, y1)
        self._redraw_selection()

    def nudge_selection(self, dx: int, dy: int) -> None:
        if self.sel_bbox is None or self.src_image is None:
            return
        w, h = self.src_image.size
        x0, y0, x1, y1 = self.sel_bbox
        sw, sh = x1 - x0, y1 - y0
        nx0 = max(0.0, min(w - sw, x0 + dx))
        ny0 = max(0.0, min(h - sh, y0 + dy))
        self.sel_bbox = (nx0, ny0, nx0 + sw, ny0 + sh)
        self._redraw_selection()
        self._emit_selection()

    def reshape_square_if_needed(self) -> None:
        if (self.free_shape_var.get() or self.sel_bbox is None
                or self.src_image is None):
            return
        x0, y0, x1, y1 = self.sel_bbox
        w, h = self.src_image.size
        side = min(x1 - x0, y1 - y0)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        nx0 = max(0.0, min(w - side, cx - side / 2))
        ny0 = max(0.0, min(h - side, cy - side / 2))
        self.sel_bbox = (nx0, ny0, nx0 + side, ny0 + side)
        self._redraw_selection()
        self._emit_selection()

    def _emit_selection(self) -> None:
        if self.on_selection_change is not None:
            self.on_selection_change(self.sel_bbox)

    # ---- public getters ----
    def selection_box(self) -> Optional[Tuple[int, int, int, int]]:
        if self.sel_bbox is None:
            return None
        x0, y0, x1, y1 = self.sel_bbox
        box = (int(round(x0)), int(round(y0)),
               int(round(x1)), int(round(y1)))
        if box[2] - box[0] < 1 or box[3] - box[1] < 1:
            return None
        return box

    def full_image_box(self) -> Optional[Tuple[int, int, int, int]]:
        if self.src_image is None:
            return None
        w, h = self.src_image.size
        return (0, 0, w, h)
