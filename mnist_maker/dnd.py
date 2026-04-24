"""Drag-and-drop base root and path parser."""
from __future__ import annotations

import tkinter as tk
from typing import List, Tuple, Type

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    _BASE: Type[tk.Tk] = TkinterDnD.Tk
    _OK = True
except Exception:  # noqa: BLE001 — missing optional dep or tcl failure
    DND_FILES = None  # type: ignore[assignment]
    _BASE = tk.Tk
    _OK = False


def base_tk_class() -> Tuple[Type[tk.Tk], bool]:
    """Return (RootClass, dnd_available)."""
    return _BASE, _OK


def parse_drop_data(raw: str) -> List[str]:
    """Parse tkdnd's brace-escaped space-separated list of paths."""
    paths: List[str] = []
    buf = ""
    in_brace = False
    for ch in raw.strip():
        if ch == "{":
            in_brace = True
        elif ch == "}":
            in_brace = False
            if buf:
                paths.append(buf)
                buf = ""
        elif ch == " " and not in_brace:
            if buf:
                paths.append(buf)
                buf = ""
        else:
            buf += ch
    if buf:
        paths.append(buf)
    return paths


def register_drop(widget, on_drop) -> bool:
    """Register ``widget`` as a file drop target. Returns True on success."""
    if not _OK:
        return False
    try:
        widget.drop_target_register(DND_FILES)
        widget.dnd_bind("<<Drop>>", on_drop)
        return True
    except Exception:
        return False
