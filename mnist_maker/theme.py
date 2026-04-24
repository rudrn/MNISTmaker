"""Visual constants and ttk style setup."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

# ---- layout / behavior ----
DEFAULT_SIZE = 28
EDITOR_TARGET_PX = 560
MIN_SIZE = 2
MAX_SIZE = 128

PREVIEW_FIT_PX = 640
MIN_ZOOM = 0.05
MAX_ZOOM = 32.0
ZOOM_FACTOR = 1.25
WHEEL_STEP = 1.10
WHEEL_FAST = 1.25

VIEWPORT_MARGIN = 64
REBUILD_DELAY_MS = 12

HANDLE_SIZE = 8
LIVE_PREVIEW_PX = 128
GALLERY_THUMB_PX = 56
GALLERY_MAX = 48

# ---- colors ----
BG = "#1e1f22"
PANEL = "#2b2d31"
PANEL_HI = "#34373d"
ACCENT = "#3b82f6"
ACCENT_HI = "#5a9bff"
DANGER = "#ef4444"
MUTED = "#8a8f98"
TEXT = "#e6e6e6"
OK_GREEN = "#b3f2b3"
WARN = "#d9a300"
SEL_COLOR = "#00ff88"
CANVAS_BG = "#0c0d0f"
EDITOR_BG = "#000000"
GRID_COLOR = "#333333"
BORDER = "#3a3d43"


def apply_style(root: tk.Tk) -> ttk.Style:
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure(".", background=BG, foreground=TEXT)
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Muted.TLabel", background=BG, foreground=MUTED)
    style.configure("TLabelframe", background=BG, foreground="#c9c9c9",
                    bordercolor=BORDER)
    style.configure("TLabelframe.Label", background=BG, foreground="#c9c9c9")
    style.configure("TButton", background=PANEL, foreground=TEXT,
                    padding=(8, 4), borderwidth=0)
    style.map("TButton", background=[("active", PANEL_HI),
                                     ("pressed", "#2a2c31"),
                                     ("disabled", BG)],
              foreground=[("disabled", MUTED)])
    style.configure("Accent.TButton", background=ACCENT, foreground="white")
    style.map("Accent.TButton", background=[("active", ACCENT_HI)])
    style.configure("Danger.TButton", background=DANGER, foreground="white")
    style.map("Danger.TButton", background=[("active", "#f05252")])
    style.configure("Tool.TButton", background=BG, foreground=TEXT,
                    padding=(6, 3), borderwidth=0)
    style.map("Tool.TButton", background=[("active", PANEL)])
    style.configure("TCheckbutton", background=BG, foreground=TEXT)
    style.map("TCheckbutton", background=[("active", BG)])
    style.configure("TSeparator", background=BORDER)
    style.configure("Horizontal.TScale", background=BG, troughcolor=PANEL)
    style.configure("Status.TLabel", background=PANEL, foreground=OK_GREEN,
                    padding=(10, 4))
    style.configure("TCombobox", fieldbackground=PANEL, background=PANEL,
                    foreground=TEXT, arrowcolor=TEXT)
    style.map("TCombobox", fieldbackground=[("readonly", PANEL)])
    style.configure("TSpinbox", fieldbackground=PANEL, background=PANEL,
                    foreground=TEXT, arrowcolor=TEXT)
    return style


def gray_hex(v: int) -> str:
    v = max(0, min(255, int(v)))
    return f"#{v:02x}{v:02x}{v:02x}"
