import os
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import numpy as np
from PIL import Image, ImageTk, ImageGrab

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    _DND_BASE = TkinterDnD.Tk
    _DND_OK = True
except Exception:
    _DND_BASE = tk.Tk
    _DND_OK = False

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DEFAULT_SIZE = 28
EDITOR_TARGET_PX = 560     # целевой размер редактора по стороне
MIN_SIZE = 2
MAX_SIZE = 128
PREVIEW_MAX = 600          # max side of the source-image preview


class MNISTMaker(_DND_BASE):
    def __init__(self):
        super().__init__()
        self.title("MNIST Maker")
        self.configure(bg="#222")

        # state
        self.src_image = None           # PIL.Image (original)
        self.src_preview = None         # PIL.Image shown on canvas
        self.src_preview_tk = None
        self.preview_scale = 1.0
        self.sel_start = None
        self.sel_rect_id = None
        self.sel_bbox_preview = None    # (x1, y1, x2, y2) in preview coords
        self.last_crop_box = None       # (l, t, r, b) в координатах исходника — для пересчёта
        self.img_size = DEFAULT_SIZE
        self.cell = max(4, EDITOR_TARGET_PX // self.img_size)
        self.pixels = np.zeros((self.img_size, self.img_size), dtype=np.uint8)
        self.editor_rects = [[None] * self.img_size for _ in range(self.img_size)]
        self.brush = 255
        self.painting = False
        self.history = []           # стек прошлого
        self.future = []            # стек для redo
        self.history_limit = 100

        os.makedirs(DATA_DIR, exist_ok=True)

        self._build_ui()
        self._render_editor()
        self._refresh_labels()
        self._setup_dnd()
        self._update_undo_buttons()

    def _setup_dnd(self):
        if not _DND_OK:
            self.status.config(
                text="drag&drop недоступен (нет tkinterdnd2)", foreground="#a60")
            return
        for w in (self, self.src_canvas):
            try:
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:
                pass

    def _on_drop(self, event):
        raw = event.data.strip()
        # tkdnd returns space-separated, braces around paths with spaces
        paths = []
        buf = ""
        in_brace = False
        for ch in raw:
            if ch == "{":
                in_brace = True
            elif ch == "}":
                in_brace = False
                if buf:
                    paths.append(buf); buf = ""
            elif ch == " " and not in_brace:
                if buf:
                    paths.append(buf); buf = ""
            else:
                buf += ch
        if buf:
            paths.append(buf)
        if paths:
            self._load_image_from_path(paths[0])

    # ---------------- UI ----------------
    def _build_ui(self):
        root = ttk.Frame(self, padding=8)
        root.pack(fill="both", expand=True)

        # top toolbar
        top = ttk.Frame(root)
        top.pack(fill="x", pady=(0, 6))
        ttk.Button(top, text="Загрузить картинку", command=self.load_image).pack(side="left")
        ttk.Button(top, text="Вставить из буфера", command=self.paste_from_clipboard).pack(side="left", padx=4)
        ttk.Button(top, text="Применить выделение (сжать в квадрат)",
                   command=self.apply_selection).pack(side="left", padx=6)
        ttk.Button(top, text="Всё изображение",
                   command=self.apply_full_image).pack(side="left")
        ttk.Label(top, text="Размер:").pack(side="left", padx=(8, 2))
        self.size_var = tk.IntVar(value=self.img_size)
        size_spin = ttk.Spinbox(
            top, from_=MIN_SIZE, to=MAX_SIZE, width=5,
            textvariable=self.size_var, command=self._on_size_change)
        size_spin.pack(side="left")
        size_spin.bind("<Return>", lambda e: self._on_size_change())
        size_spin.bind("<FocusOut>", lambda e: self._on_size_change())
        ttk.Button(top, text="Очистить", command=self.clear_pixels).pack(side="left", padx=(8, 0))
        ttk.Button(top, text="Инвертировать", command=self.invert_pixels).pack(side="left", padx=6)
        self.undo_btn = ttk.Button(top, text="◀ Undo", command=self.undo)
        self.undo_btn.pack(side="left")
        self.redo_btn = ttk.Button(top, text="Redo ▶", command=self.redo)
        self.redo_btn.pack(side="left", padx=4)

        # глобальные хоткеи
        for seq in ("<Command-z>", "<Control-z>"):
            self.bind_all(seq, lambda e: (self.undo(), "break"))
        for seq in ("<Command-Shift-Z>", "<Control-Shift-Z>", "<Command-y>", "<Control-y>"):
            self.bind_all(seq, lambda e: (self.redo(), "break"))
        for seq in ("<Command-v>", "<Control-v>"):
            self.bind_all(seq, lambda e: (self.paste_from_clipboard(), "break"))

        # main body: left = source image canvas, right = 28x28 editor + controls
        body = ttk.Frame(root)
        body.pack(fill="both", expand=True)

        # left panel
        left = ttk.LabelFrame(body, text="Исходное изображение (выдели область ЛКМ)")
        left.pack(side="left", fill="both", expand=True, padx=(0, 6))
        self.src_canvas = tk.Canvas(left, bg="#111", width=EDITOR_TARGET_PX, height=EDITOR_TARGET_PX,
                                    highlightthickness=0, cursor="crosshair")
        self.src_canvas.pack(fill="both", expand=True)
        self.src_canvas.bind("<ButtonPress-1>", self._on_sel_down)
        self.src_canvas.bind("<B1-Motion>", self._on_sel_drag)
        self.src_canvas.bind("<ButtonRelease-1>", self._on_sel_up)

        # right panel
        right = ttk.Frame(body)
        right.pack(side="left", fill="y")

        self.editor_label_frame = ttk.LabelFrame(
            right, text=f"Редактор {self.img_size}×{self.img_size} (ЛКМ — красить, ПКМ — стирать)")
        ed_frame = self.editor_label_frame
        ed_frame.pack(fill="x")
        ed_px = self.cell * self.img_size
        self.editor = tk.Canvas(ed_frame, width=ed_px, height=ed_px,
                                bg="#000", highlightthickness=1, highlightbackground="#444")
        self.editor.pack()
        self.editor.bind("<ButtonPress-1>", lambda e: self._paint(e, self.brush, start=True))
        self.editor.bind("<B1-Motion>", lambda e: self._paint(e, self.brush))
        self.editor.bind("<ButtonRelease-1>", self._paint_end)
        self.editor.bind("<ButtonPress-3>", lambda e: self._paint(e, 0, start=True))
        self.editor.bind("<B3-Motion>", lambda e: self._paint(e, 0))
        self.editor.bind("<ButtonRelease-3>", self._paint_end)

        brush_f = ttk.Frame(right)
        brush_f.pack(fill="x", pady=4)
        ttk.Label(brush_f, text="Кисть:").pack(side="left")
        self.brush_var = tk.IntVar(value=self.brush)
        ttk.Scale(brush_f, from_=0, to=255, orient="horizontal",
                  variable=self.brush_var,
                  command=lambda v: setattr(self, "brush", int(float(v)))
                  ).pack(side="left", fill="x", expand=True, padx=6)

        # labels
        lbl_frame = ttk.LabelFrame(right, text="Лейбл")
        lbl_frame.pack(fill="x", pady=(6, 0))
        self.label_var = tk.StringVar()
        self.label_combo = ttk.Combobox(lbl_frame, textvariable=self.label_var, state="readonly")
        self.label_combo.pack(fill="x", padx=4, pady=4)
        row = ttk.Frame(lbl_frame)
        row.pack(fill="x", padx=4, pady=(0, 4))
        ttk.Button(row, text="+ новый", command=self.add_label).pack(side="left")
        ttk.Button(row, text="обновить", command=self._refresh_labels).pack(side="left", padx=4)

        # save
        save = ttk.Frame(right)
        save.pack(fill="x", pady=8)
        ttk.Button(save, text="Сохранить", command=self.save_sample).pack(fill="x")
        self.status = ttk.Label(right, text="", foreground="#0a0")
        self.status.pack(fill="x")

    # ---------------- image loading / selection ----------------
    def load_image(self):
        path = filedialog.askopenfilename(
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.gif *.tiff *.webp"), ("All", "*.*")])
        if not path:
            return
        self._load_image_from_path(path)

    def _load_image_from_path(self, path):
        try:
            img = Image.open(path).convert("RGB")
        except Exception as e:
            messagebox.showerror("MNIST Maker", f"Не удалось открыть файл:\n{path}\n\n{e}")
            return
        self._set_source_image(img)

    def paste_from_clipboard(self, *_):
        try:
            data = ImageGrab.grabclipboard()
        except Exception as e:
            messagebox.showerror("MNIST Maker", f"Не удалось прочитать буфер:\n{e}")
            return
        img = None
        if isinstance(data, Image.Image):
            img = data
        elif isinstance(data, list) and data:
            # список путей к файлам
            try:
                img = Image.open(data[0])
            except Exception as e:
                messagebox.showerror("MNIST Maker", f"Не удалось открыть файл из буфера:\n{e}")
                return
        if img is None:
            self.status.config(text="В буфере нет картинки", foreground="#a60")
            return
        self._set_source_image(img.convert("RGB"))
        self.status.config(text="Вставлено из буфера", foreground="#0a0")

    def _set_source_image(self, img):
        self.src_image = img
        w, h = img.size
        self.preview_scale = min(PREVIEW_MAX / w, PREVIEW_MAX / h, 1.0)
        pw, ph = max(1, int(w * self.preview_scale)), max(1, int(h * self.preview_scale))
        self.src_preview = img.resize((pw, ph), Image.LANCZOS)
        self.src_preview_tk = ImageTk.PhotoImage(self.src_preview)
        self.src_canvas.config(width=pw, height=ph)
        self.src_canvas.delete("all")
        self.src_canvas.create_image(0, 0, anchor="nw", image=self.src_preview_tk)
        # дефолтное выделение — центрированный квадрат по короткой стороне
        side = min(pw, ph)
        x0 = (pw - side) // 2
        y0 = (ph - side) // 2
        self.sel_bbox_preview = (x0, y0, x0 + side, y0 + side)
        self.sel_rect_id = self.src_canvas.create_rectangle(
            x0, y0, x0 + side, y0 + side, outline="#0f0", width=2)

    def _on_sel_down(self, e):
        if self.src_preview is None:
            return
        self.sel_start = (e.x, e.y)
        if self.sel_rect_id is not None:
            self.src_canvas.delete(self.sel_rect_id)
        self.sel_rect_id = self.src_canvas.create_rectangle(e.x, e.y, e.x, e.y,
                                                            outline="#0f0", width=2)

    def _on_sel_drag(self, e):
        if self.sel_start is None:
            return
        x0, y0 = self.sel_start
        pw, ph = self.src_preview.size
        x1 = max(0, min(pw, e.x))
        y1 = max(0, min(ph, e.y))
        self.src_canvas.coords(self.sel_rect_id, x0, y0, x1, y1)

    def _on_sel_up(self, e):
        if self.sel_rect_id is None:
            return
        coords = self.src_canvas.coords(self.sel_rect_id)
        if len(coords) != 4:
            return
        x0, y0, x1, y1 = coords
        if abs(x1 - x0) < 2 or abs(y1 - y0) < 2:
            self.src_canvas.delete(self.sel_rect_id)
            self.sel_rect_id = None
            self.sel_bbox_preview = None
            return
        self.sel_bbox_preview = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))

    def apply_selection(self):
        if self.src_image is None or self.sel_bbox_preview is None:
            messagebox.showinfo("MNIST Maker", "Загрузите изображение и выделите область.")
            return
        x0, y0, x1, y1 = self.sel_bbox_preview
        s = 1.0 / self.preview_scale
        box = (int(x0 * s), int(y0 * s), int(x1 * s), int(y1 * s))
        self._apply_crop_box(box)

    def apply_full_image(self):
        if self.src_image is None:
            messagebox.showinfo("MNIST Maker", "Сначала загрузите изображение.")
            return
        w, h = self.src_image.size
        self._apply_crop_box((0, 0, w, h))

    def _apply_crop_box(self, box):
        crop = self.src_image.crop(box)
        gray = crop.convert("L").resize((self.img_size, self.img_size), Image.LANCZOS)
        self._push_history()
        self.pixels = np.array(gray, dtype=np.uint8)
        self.last_crop_box = box
        self._render_editor()

    # ---------------- editor ----------------
    def _render_editor(self):
        self.editor.delete("all")
        n = self.img_size
        c = self.cell
        ed_px = n * c
        self.editor.config(width=ed_px, height=ed_px)
        outline = "#222" if c >= 6 else ""
        self.editor_rects = [[None] * n for _ in range(n)]
        for y in range(n):
            for x in range(n):
                v = int(self.pixels[y, x])
                color = f"#{v:02x}{v:02x}{v:02x}"
                x0 = x * c
                y0 = y * c
                rid = self.editor.create_rectangle(x0, y0, x0 + c, y0 + c,
                                                   fill=color, outline=outline)
                self.editor_rects[y][x] = rid

    def _update_cell(self, x, y, v):
        self.pixels[y, x] = v
        color = f"#{v:02x}{v:02x}{v:02x}"
        self.editor.itemconfig(self.editor_rects[y][x], fill=color)

    def _paint(self, e, value, start=False):
        if start:
            self._push_history()
            self.painting = True
        if not self.painting:
            return
        x = e.x // self.cell
        y = e.y // self.cell
        if 0 <= x < self.img_size and 0 <= y < self.img_size:
            self._update_cell(x, y, v=value)

    def _paint_end(self, _e):
        self.painting = False

    def clear_pixels(self):
        self._push_history()
        self.pixels[:] = 0
        self._render_editor()

    # ---------------- size ----------------
    def _on_size_change(self):
        try:
            n = int(self.size_var.get())
        except (tk.TclError, ValueError):
            self.size_var.set(self.img_size)
            return
        n = max(MIN_SIZE, min(MAX_SIZE, n))
        if n == self.img_size:
            return
        self._push_history()
        if self.src_image is not None and self.last_crop_box is not None:
            crop = self.src_image.crop(self.last_crop_box)
            img = crop.convert("L").resize((n, n), Image.LANCZOS)
        else:
            img = Image.fromarray(self.pixels, mode="L").resize((n, n), Image.NEAREST)
        self.pixels = np.array(img, dtype=np.uint8)
        self.img_size = n
        self.cell = max(4, EDITOR_TARGET_PX // n)
        self.size_var.set(n)
        self.editor_label_frame.config(
            text=f"Редактор {n}×{n} (ЛКМ — красить, ПКМ — стирать)")
        self._render_editor()

    def invert_pixels(self):
        self._push_history()
        self.pixels = 255 - self.pixels
        self._render_editor()

    # ---------------- undo / redo ----------------
    def _snapshot(self):
        return (self.img_size, self.cell, self.pixels.copy())

    def _restore(self, snap):
        n, c, px = snap
        self.img_size, self.cell, self.pixels = n, c, px
        self.size_var.set(n)
        self.editor_label_frame.config(
            text=f"Редактор {n}×{n} (ЛКМ — красить, ПКМ — стирать)")
        self._render_editor()

    def _push_history(self):
        self.history.append(self._snapshot())
        if len(self.history) > self.history_limit:
            self.history.pop(0)
        self.future.clear()
        self._update_undo_buttons()

    def undo(self, *_):
        if not self.history:
            return
        self.future.append(self._snapshot())
        self._restore(self.history.pop())
        self._update_undo_buttons()

    def redo(self, *_):
        if not self.future:
            return
        self.history.append(self._snapshot())
        self._restore(self.future.pop())
        self._update_undo_buttons()

    def _update_undo_buttons(self):
        self.undo_btn.state(["!disabled"] if self.history else ["disabled"])
        self.redo_btn.state(["!disabled"] if self.future else ["disabled"])

    # ---------------- labels ----------------
    def _refresh_labels(self):
        labels = []
        if os.path.isdir(DATA_DIR):
            labels = sorted([d for d in os.listdir(DATA_DIR)
                             if os.path.isdir(os.path.join(DATA_DIR, d))])
        self.label_combo["values"] = labels
        if labels and not self.label_var.get():
            self.label_var.set(labels[0])

    def add_label(self):
        name = simpledialog.askstring("Новый лейбл", "Название лейбла:", parent=self)
        if not name:
            return
        name = name.strip()
        if not name:
            return
        os.makedirs(os.path.join(DATA_DIR, name), exist_ok=True)
        self._refresh_labels()
        self.label_var.set(name)

    # ---------------- saving ----------------
    def save_sample(self):
        label = self.label_var.get().strip()
        if not label:
            messagebox.showwarning("MNIST Maker", "Выбери или создай лейбл.")
            return
        folder = os.path.join(DATA_DIR, label)
        os.makedirs(folder, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S") + f"_{int(time.time()*1000) % 1000:03d}"
        base = os.path.join(folder, stamp)
        np.save(base + ".npy", self.pixels)
        Image.fromarray(self.pixels, mode="L").save(base + ".png")
        self.status.config(text=f"Сохранено: {label}/{stamp}.npy")


def main():
    MNISTMaker().mainloop()


if __name__ == "__main__":
    main()
