"""Bounded undo/redo stack for editor state."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional

import numpy as np


@dataclass
class Snapshot:
    size: int
    pixels: np.ndarray


class UndoStack:
    def __init__(self, limit: int = 100,
                 on_change: Optional[Callable[[], None]] = None):
        self.limit = limit
        self.past: List[Snapshot] = []
        self.future: List[Snapshot] = []
        self.on_change = on_change

    def push(self, snap: Snapshot) -> None:
        self.past.append(snap)
        if len(self.past) > self.limit:
            self.past.pop(0)
        self.future.clear()
        self._notify()

    def undo(self, current: Snapshot) -> Optional[Snapshot]:
        if not self.past:
            return None
        self.future.append(current)
        snap = self.past.pop()
        self._notify()
        return snap

    def redo(self, current: Snapshot) -> Optional[Snapshot]:
        if not self.future:
            return None
        self.past.append(current)
        snap = self.future.pop()
        self._notify()
        return snap

    @property
    def can_undo(self) -> bool:
        return bool(self.past)

    @property
    def can_redo(self) -> bool:
        return bool(self.future)

    def _notify(self) -> None:
        if self.on_change is not None:
            self.on_change()
