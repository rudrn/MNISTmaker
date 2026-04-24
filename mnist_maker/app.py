"""Main application window."""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Optional, Tuple

import numpy as np
from PIL import Image, ImageGrab

from . import theme as T
from . import image_ops
from .dnd import base_tk_class, parse_drop_data, register_drop
from .editor_view import EditorView
from .gallery import GalleryView
from .history import Snapshot, UndoStack
from .sidebar import SideBar
from .source_view import SourceView
from .storage import LabelStore, Sample
from .toolbar import Toolbar

_RootBase, _DND_OK = base_tk_class()


class MNISTMakerApp(_RootBase):
    def __init__(self) -> None:
        super().__init__()
        self.title("MNIST Maker")
        self.configure(bg=T.BG)
        self.minsize(1100, 720)
        T.apply_style(self)

        # --- persisted state ---
        self.store = LabelStore()

        # --- editor state ---
        self.img_size = T.DEFAULT_SIZE
        self.pixels = np.zeros((self.img_size, self.img_size), dtype=np.uint8)

        # --- tk vars ---
        self.free_shape_var = tk.BooleanVar(value=False)
        self.size_var = tk.IntVar(value=self.img_size)
        self.brush_var = tk.IntVar(value=255)
        self.radius_var = tk.IntVar(value=1)
        self.contrast_var = tk.DoubleVar(value=1.0)
        self.threshold_var = tk.IntVar(value=128)
        self.label_var = tk.StringVar()

        # --- transient state ---
        self._contrast_baseline: Optional[np.ndarray] = None
        self._threshold_baseline: Optional[np.ndarray] = None
        self._suppress_history = False
        self._status_clear_job: Optional[str] = None

        # --- history ---
        self.history = UndoStack(limit=100, on_change=self._update_undo_btns)

        # --- UI ---
        self._build_ui()
        self._bind_hotkeys()
        self._setup_dnd()

        # initial paint
        self.editor.refresh()
        self._refresh_labels()
        self._refresh_gallery()
        self._update_status()

    # ====================================================================
    # UI construction
    # ====================================================================
    def _build_ui(self) -> None:
        root = ttk.Frame(self, padding=6)
        root.pack(fill="both", expand=True)

        self.toolbar = Toolbar(
            root,
            free_shape_var=self.free_shape_var,
            size_var=self.size_var,
            size_min=T.MIN_SIZE, size_max=T.MAX_SIZE,
            on_open=self.load_image,
            on_paste=self.paste_from_clipboard,
            on_apply=self.apply_selection,
            on_apply_full=self.apply_full_image,
            on_undo=self.undo,
            on_redo=self.redo,
            on_zoom_in=lambda: self.source.zoom_mul(T.ZOOM_FACTOR),
            on_zoom_out=lambda: self.source.zoom_mul(1.0 / T.ZOOM_FACTOR),
            on_zoom_fit=lambda: self.source.zoom_fit(),
            on_zoom_100=lambda: self.source.zoom_100(),
            on_free_shape=self._on_free_shape_toggle,
            on_size_change=self._on_size_change,
            on_clear=self.clear_pixels,
            on_invert=self.invert_pixels,
            on_binarize=self.binarize_pixels,
        )
        self.toolbar.pack(fill="x", pady=(0, 6))

        paned = ttk.Panedwindow(root, orient="horizontal")
        paned.pack(fill="both", expand=True)

        # left: source
        left = ttk.Frame(paned)
        paned.add(left, weight=3)
        self.source = SourceView(
            left, free_shape_var=self.free_shape_var,
            on_selection_change=self._on_selection_change,
            on_zoom_change=self.toolbar.set_zoom,
            on_apply=self.apply_selection)
        self.source.pack(fill="both", expand=True)

        # right: editor + gallery + sidebar
        right = ttk.Frame(paned)
        paned.add(right, weight=2)

        # editor + sidebar side by side
        right_top = ttk.Frame(right); right_top.pack(fill="x")
        self.editor = EditorView(
            right_top,
            get_pixels=lambda: self.pixels,
            get_size=lambda: self.img_size,
            get_brush=lambda: self.brush_var.get(),
            get_radius=lambda: self.radius_var.get(),
            on_stroke_begin=self._push_snapshot,
            on_change=self._on_editor_change)
        self.editor.pack(side="left")

        self.sidebar = SideBar(
            right_top,
            brush_var=self.brush_var,
            radius_var=self.radius_var,
            contrast_var=self.contrast_var,
            threshold_var=self.threshold_var,
            label_var=self.label_var,
            on_brush_change=self._on_brush_change,
            on_contrast=self._on_contrast,
            on_contrast_reset=self._reset_contrast,
            on_threshold=self._on_threshold,
            on_threshold_reset=self._reset_threshold,
            on_autocrop=self.autocrop_content,
            on_add_label=self.add_label,
            on_refresh_labels=self._refresh_labels,
            on_save=self.save_sample)
        self.sidebar.pack(side="left", fill="both", expand=True,
                          padx=(10, 0))

        # bottom: gallery under editor
        self.gallery = GalleryView(
            right,
            on_pick=self._load_sample,
            on_delete=self._delete_sample)
        self.gallery.pack(fill="x", pady=(10, 0))

        # status bar
        self.status = ttk.Label(root, text="", style="Status.TLabel",
                                anchor="w")
        self.status.pack(fill="x", pady=(6, 0))

    # ====================================================================
    # Hotkeys / DnD
    # ====================================================================
    def _bind_hotkeys(self) -> None:
        binds = {
            ("<Command-z>", "<Control-z>"): lambda e: (self.undo(), "break"),
            ("<Command-Shift-Z>", "<Control-Shift-Z>",
             "<Command-y>", "<Control-y>"): lambda e: (self.redo(), "break"),
            ("<Command-v>", "<Control-v>"):
                lambda e: (self.paste_from_clipboard(), "break"),
            ("<Command-s>", "<Control-s>"):
                lambda e: (self.save_sample(), "break"),
            ("<Command-o>", "<Control-o>"):
                lambda e: (self.load_image(), "break"),
            ("<Return>", "<KP_Enter>"):
                lambda e: (self._apply_if_possible(e), None),
        }
        for seqs, fn in binds.items():
            for s in seqs:
                self.bind_all(s, fn)

        # arrows → nudge selection
        for key, delta in (("<Left>", (-1, 0)), ("<Right>", (1, 0)),
                           ("<Up>", (0, -1)), ("<Down>", (0, 1)),
                           ("<Shift-Left>", (-10, 0)), ("<Shift-Right>", (10, 0)),
                           ("<Shift-Up>", (0, -10)), ("<Shift-Down>", (0, 10))):
            self.bind_all(key, lambda e, d=delta: self._arrow(e, *d))

        # digit hotkeys → quick label pick
        for d in "0123456789":
            self.bind_all(f"<KeyPress-{d}>",
                          lambda e, d=d: self._digit_label(e, d))

    def _in_entry(self) -> bool:
        w = self.focus_get()
        return isinstance(w, (ttk.Entry, ttk.Spinbox, ttk.Combobox,
                              tk.Entry, tk.Spinbox))

    def _arrow(self, _e, dx: int, dy: int) -> None:
        if self._in_entry():
            return
        self.source.nudge_selection(dx, dy)
        self._update_status()

    def _apply_if_possible(self, _e) -> None:
        if self._in_entry():
            return
        if self.source.sel_bbox is not None:
            self.apply_selection()

    def _digit_label(self, _e, digit: str) -> None:
        if self._in_entry():
            return
        labels = self.store.list_labels()
        if digit in labels:
            self.label_var.set(digit)
            self._refresh_labels()   # keeps combo shown value consistent
            self._refresh_gallery()
            self._toast(f"Лейбл: {digit}")

    def _setup_dnd(self) -> None:
        if not _DND_OK:
            self._set_status(
                "drag&drop недоступен (установите tkinterdnd2)", T.WARN)
            return
        for w in (self, self.source.canvas):
            register_drop(w, self._on_drop)

    def _on_drop(self, event) -> None:
        paths = parse_drop_data(event.data)
        if paths:
            self._load_image_from_path(paths[0])

    # ====================================================================
    # Source image I/O
    # ====================================================================
    def load_image(self) -> None:
        path = filedialog.askopenfilename(
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.gif *.tiff *.webp"),
                       ("All", "*.*")])
        if path:
            self._load_image_from_path(path)

    def _load_image_from_path(self, path: str) -> None:
        try:
            img = Image.open(path).convert("RGB")
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(
                "MNIST Maker", f"Не удалось открыть:\n{path}\n\n{e}")
            return
        self.source.set_image(img)
        self._toast(f"Загружено: {img.size[0]}×{img.size[1]}")

    def paste_from_clipboard(self, *_) -> None:
        try:
            data = ImageGrab.grabclipboard()
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("MNIST Maker", f"Буфер недоступен:\n{e}")
            return
        img: Optional[Image.Image] = None
        if isinstance(data, Image.Image):
            img = data
        elif isinstance(data, list) and data:
            try:
                img = Image.open(data[0])
            except Exception as e:  # noqa: BLE001
                messagebox.showerror("MNIST Maker", f"Не удалось открыть:\n{e}")
                return
        if img is None:
            self._toast("В буфере нет картинки", T.WARN)
            return
        self.source.set_image(img.convert("RGB"))
        self._toast("Вставлено из буфера")

    # ====================================================================
    # Selection → editor
    # ====================================================================
    def apply_selection(self) -> None:
        if self.source.src_image is None:
            messagebox.showinfo("MNIST Maker", "Сначала загрузи картинку.")
            return
        box = self.source.selection_box()
        if box is None:
            messagebox.showinfo("MNIST Maker", "Выдели область на картинке.")
            return
        self._apply_crop_box(box)

    def apply_full_image(self) -> None:
        box = self.source.full_image_box()
        if box is None:
            messagebox.showinfo("MNIST Maker", "Сначала загрузи картинку.")
            return
        self._apply_crop_box(box)

    def _apply_crop_box(self, box: Tuple[int, int, int, int]) -> None:
        assert self.source.src_image is not None
        self._push_snapshot()
        self.pixels = image_ops.crop_and_resize(
            self.source.src_image, box, self.img_size)
        self._invalidate_baselines()
        self.editor.refresh()
        self._toast("Применено")

    def _on_selection_change(self, _bbox) -> None:
        self._update_live_preview()
        self._update_status()

    def _update_live_preview(self) -> None:
        box = self.source.selection_box()
        if box is None or self.source.src_image is None:
            self.sidebar.set_preview(None)
            return
        try:
            preview = image_ops.crop_and_resize(
                self.source.src_image, box, self.img_size)
        except Exception:  # noqa: BLE001
            self.sidebar.set_preview(None)
            return
        self.sidebar.set_preview(preview)

    # ====================================================================
    # Editor / filters
    # ====================================================================
    def _on_editor_change(self) -> None:
        # user painted: drop baselines so slider starts fresh next time
        pass

    def _on_brush_change(self, value: int) -> None:
        self.sidebar.set_brush_swatch(value)

    def clear_pixels(self) -> None:
        self._push_snapshot()
        self.pixels[:] = 0
        self._invalidate_baselines()
        self.editor.refresh()

    def invert_pixels(self) -> None:
        self._push_snapshot()
        self.pixels = image_ops.invert(self.pixels)
        self._invalidate_baselines()
        self.editor.refresh()

    def binarize_pixels(self) -> None:
        self._push_snapshot()
        self.pixels = image_ops.binarize(self.pixels)
        self._invalidate_baselines()
        self.editor.refresh()

    def autocrop_content(self) -> None:
        new = image_ops.autocrop_center(self.pixels)
        if new is None:
            self._toast("Пустой кадр — нечего центрировать", T.WARN)
            return
        self._push_snapshot()
        self.pixels = new
        self._invalidate_baselines()
        self.editor.refresh()
        self._toast("Центрировано по контенту")

    # ---- contrast ----
    def _on_contrast(self, factor: float) -> None:
        if self._contrast_baseline is None:
            if abs(factor - 1.0) < 1e-3:
                return
            self._push_snapshot()
            self._contrast_baseline = self.pixels.copy()
        self.pixels = image_ops.apply_contrast(self._contrast_baseline, factor)
        self.editor.refresh()

    def _reset_contrast(self) -> None:
        if self._contrast_baseline is not None:
            self.pixels = self._contrast_baseline.copy()
            self.editor.refresh()
        self._contrast_baseline = None
        if abs(float(self.contrast_var.get()) - 1.0) > 1e-6:
            self.contrast_var.set(1.0)

    # ---- threshold ----
    def _on_threshold(self, thr: int) -> None:
        if self._threshold_baseline is None:
            self._push_snapshot()
            self._threshold_baseline = self.pixels.copy()
        self.pixels = image_ops.apply_threshold(self._threshold_baseline, thr)
        self.editor.refresh()

    def _reset_threshold(self) -> None:
        if self._threshold_baseline is not None:
            self.pixels = self._threshold_baseline.copy()
            self.editor.refresh()
        self._threshold_baseline = None
        self.threshold_var.set(128)

    def _invalidate_baselines(self) -> None:
        self._contrast_baseline = None
        self._threshold_baseline = None
        if abs(float(self.contrast_var.get()) - 1.0) > 1e-6:
            self.contrast_var.set(1.0)
        if self.threshold_var.get() != 128:
            self.threshold_var.set(128)

    # ====================================================================
    # Size / free-shape
    # ====================================================================
    def _on_size_change(self) -> None:
        try:
            n = int(self.size_var.get())
        except (tk.TclError, ValueError):
            self.size_var.set(self.img_size)
            return
        n = max(T.MIN_SIZE, min(T.MAX_SIZE, n))
        if n == self.img_size:
            return
        self._push_snapshot()
        # re-derive from source if we have a crop box anchor
        if self.source.src_image is not None:
            box = self.source.selection_box()
            if box is not None:
                self.pixels = image_ops.crop_and_resize(
                    self.source.src_image, box, n)
            else:
                self.pixels = image_ops.resize_pixels(self.pixels, n)
        else:
            self.pixels = image_ops.resize_pixels(self.pixels, n)
        self.img_size = n
        self.size_var.set(n)
        self._invalidate_baselines()
        self.editor.reset_canvas()
        self._update_status()

    def _on_free_shape_toggle(self) -> None:
        self.source.reshape_square_if_needed()
        self._update_live_preview()
        self._update_status()

    # ====================================================================
    # History
    # ====================================================================
    def _push_snapshot(self) -> None:
        if self._suppress_history:
            return
        self.history.push(Snapshot(self.img_size, self.pixels.copy()))

    def undo(self, *_) -> None:
        current = Snapshot(self.img_size, self.pixels.copy())
        snap = self.history.undo(current)
        if snap is None:
            return
        self._restore(snap)

    def redo(self, *_) -> None:
        current = Snapshot(self.img_size, self.pixels.copy())
        snap = self.history.redo(current)
        if snap is None:
            return
        self._restore(snap)

    def _restore(self, snap: Snapshot) -> None:
        size_changed = snap.size != self.img_size
        self.img_size = snap.size
        self.pixels = snap.pixels
        self.size_var.set(self.img_size)
        self._invalidate_baselines()
        if size_changed:
            self.editor.reset_canvas()
        else:
            self.editor.refresh()
        self._update_status()

    def _update_undo_btns(self) -> None:
        self.toolbar.set_undo(self.history.can_undo, self.history.can_redo)

    # ====================================================================
    # Labels & gallery
    # ====================================================================
    def _refresh_labels(self) -> None:
        labels = self.store.list_labels()
        counts = {lbl: self.store.count(lbl) for lbl in labels}
        self.sidebar.set_labels(labels, counts)
        if labels and not self.label_var.get():
            self.label_var.set(labels[0])
        self._refresh_gallery()

    def _refresh_gallery(self) -> None:
        label = self.sidebar.current_label()
        if not label:
            self.gallery.set_samples([])
            return
        samples = self.store.list_samples(label, limit=T.GALLERY_MAX)
        self.gallery.set_samples(samples)

    def add_label(self) -> None:
        name = simpledialog.askstring("Новый лейбл", "Название лейбла:",
                                      parent=self)
        if not name or not name.strip():
            return
        name = self.store.ensure_label(name)
        self._refresh_labels()
        self.label_var.set(name)
        self._refresh_gallery()

    def save_sample(self, *_) -> None:
        label = self.sidebar.current_label()
        if not label:
            messagebox.showwarning("MNIST Maker", "Выбери или создай лейбл.")
            return
        sample = self.store.save(label, self.pixels)
        self._toast(f"✓ Сохранено: {label}/{sample.stamp}.png")
        self._refresh_labels()

    def _load_sample(self, sample: Sample) -> None:
        try:
            arr = self.store.load(sample)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("MNIST Maker", f"Не удалось загрузить:\n{e}")
            return
        self._push_snapshot()
        n = arr.shape[0]
        if n != self.img_size:
            self.img_size = n
            self.size_var.set(n)
            self.pixels = arr.astype(np.uint8)
            self.editor.reset_canvas()
        else:
            self.pixels = arr.astype(np.uint8)
            self.editor.refresh()
        self._invalidate_baselines()
        self._toast(f"Открыт {sample.label}/{sample.stamp}")

    def _delete_sample(self, sample: Sample) -> None:
        if not messagebox.askyesno(
                "MNIST Maker",
                f"Удалить сэмпл {sample.label}/{sample.stamp}?"):
            return
        self.store.delete(sample)
        self._toast(f"Удалено: {sample.label}/{sample.stamp}", T.WARN)
        self._refresh_labels()

    # ====================================================================
    # Status
    # ====================================================================
    def _set_status(self, text: str, color: str = T.OK_GREEN) -> None:
        self.status.config(text=text, foreground=color)

    def _toast(self, text: str, color: str = T.OK_GREEN,
               timeout_ms: int = 3000) -> None:
        self._set_status(text, color)
        if self._status_clear_job is not None:
            try:
                self.after_cancel(self._status_clear_job)
            except Exception:  # noqa: BLE001
                pass
        self._status_clear_job = self.after(timeout_ms, self._update_status)

    def _update_status(self) -> None:
        self._status_clear_job = None
        parts = [f"{self.img_size}×{self.img_size}"]
        if self.source.src_image is not None:
            w, h = self.source.src_image.size
            parts.append(f"src: {w}×{h}")
            parts.append(f"zoom: {int(round(self.source.user_zoom * 100))}%")
        box = self.source.selection_box()
        if box is not None:
            parts.append(
                f"sel: {box[2]-box[0]}×{box[3]-box[1]} @ ({box[0]}, {box[1]})")
        label = self.sidebar.current_label() if hasattr(self, "sidebar") else ""
        if label:
            parts.append(f"label: {label} ({self.store.count(label)})")
        self._set_status("   ·   ".join(parts))


def main() -> None:
    MNISTMakerApp().mainloop()
