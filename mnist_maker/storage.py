"""Label and sample persistence."""
from __future__ import annotations

import glob
import os
import time
from dataclasses import dataclass
from typing import List, Optional

import numpy as np
from PIL import Image

DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


@dataclass(frozen=True)
class Sample:
    label: str
    stamp: str
    npy_path: str
    png_path: str


class LabelStore:
    def __init__(self, root: str = DATA_DIR):
        self.root = root
        os.makedirs(root, exist_ok=True)

    # ---- labels ----
    def list_labels(self) -> List[str]:
        if not os.path.isdir(self.root):
            return []
        return sorted(d for d in os.listdir(self.root)
                      if os.path.isdir(os.path.join(self.root, d)))

    def ensure_label(self, name: str) -> str:
        name = name.strip()
        os.makedirs(os.path.join(self.root, name), exist_ok=True)
        return name

    def count(self, label: str) -> int:
        d = os.path.join(self.root, label)
        if not os.path.isdir(d):
            return 0
        return len(glob.glob(os.path.join(d, "*.npy")))

    # ---- samples ----
    def list_samples(self, label: str, limit: Optional[int] = None
                     ) -> List[Sample]:
        d = os.path.join(self.root, label)
        if not os.path.isdir(d):
            return []
        files = sorted(glob.glob(os.path.join(d, "*.npy")),
                       key=os.path.getmtime, reverse=True)
        if limit is not None:
            files = files[:limit]
        out: List[Sample] = []
        for npy in files:
            stamp = os.path.splitext(os.path.basename(npy))[0]
            out.append(Sample(label=label, stamp=stamp, npy_path=npy,
                              png_path=os.path.join(d, stamp + ".png")))
        return out

    def save(self, label: str, pixels: np.ndarray) -> Sample:
        label = self.ensure_label(label)
        d = os.path.join(self.root, label)
        stamp = time.strftime("%Y%m%d_%H%M%S") + \
            f"_{int(time.time() * 1000) % 1000:03d}"
        npy = os.path.join(d, stamp + ".npy")
        png = os.path.join(d, stamp + ".png")
        np.save(npy, pixels)
        Image.fromarray(pixels, mode="L").save(png)
        return Sample(label=label, stamp=stamp, npy_path=npy, png_path=png)

    def load(self, sample: Sample) -> np.ndarray:
        return np.load(sample.npy_path)

    def delete(self, sample: Sample) -> None:
        for p in (sample.npy_path, sample.png_path):
            try:
                os.remove(p)
            except FileNotFoundError:
                pass
