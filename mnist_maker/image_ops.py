"""Pure image / array helpers."""
from __future__ import annotations

from typing import Optional, Tuple

import numpy as np
from PIL import Image


def crop_and_resize(src: Image.Image, box: Tuple[int, int, int, int],
                    size: int) -> np.ndarray:
    crop = src.crop(box).convert("L").resize((size, size), Image.LANCZOS)
    return np.array(crop, dtype=np.uint8)


def apply_contrast(baseline: np.ndarray, factor: float) -> np.ndarray:
    out = (baseline.astype(np.float32) - 128.0) * factor + 128.0
    return np.clip(out, 0, 255).astype(np.uint8)


def apply_threshold(baseline: np.ndarray, thr: int) -> np.ndarray:
    return np.where(baseline >= thr, 255, 0).astype(np.uint8)


def invert(pixels: np.ndarray) -> np.ndarray:
    return (255 - pixels).astype(np.uint8)


def binarize(pixels: np.ndarray, thr: int = 128) -> np.ndarray:
    return np.where(pixels >= thr, 255, 0).astype(np.uint8)


def content_bbox(pixels: np.ndarray, thr: int = 16
                 ) -> Optional[Tuple[int, int, int, int]]:
    """Tight bbox of pixels > thr; None if frame is blank."""
    mask = pixels > thr
    if not mask.any():
        return None
    rows = np.where(mask.any(axis=1))[0]
    cols = np.where(mask.any(axis=0))[0]
    return int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1


def autocrop_center(pixels: np.ndarray, pad_frac: float = 0.10
                    ) -> Optional[np.ndarray]:
    """Crop to content bbox with padding, then resize back to original size."""
    n = pixels.shape[0]
    bbox = content_bbox(pixels)
    if bbox is None:
        return None
    x0, y0, x1, y1 = bbox
    w, h = x1 - x0, y1 - y0
    side = max(w, h)
    pad = max(1, int(round(side * pad_frac)))
    side = side + 2 * pad
    cx = (x0 + x1) / 2
    cy = (y0 + y1) / 2
    nx0 = int(round(cx - side / 2))
    ny0 = int(round(cy - side / 2))
    nx1 = nx0 + side
    ny1 = ny0 + side
    # pad canvas if bbox exceeds frame
    pad_l = max(0, -nx0)
    pad_t = max(0, -ny0)
    pad_r = max(0, nx1 - n)
    pad_b = max(0, ny1 - n)
    canvas = np.pad(pixels, ((pad_t, pad_b), (pad_l, pad_r)),
                    mode="constant", constant_values=0)
    nx0 += pad_l; nx1 += pad_l
    ny0 += pad_t; ny1 += pad_t
    crop = canvas[ny0:ny1, nx0:nx1]
    if crop.size == 0:
        return None
    img = Image.fromarray(crop, mode="L").resize((n, n), Image.LANCZOS)
    return np.array(img, dtype=np.uint8)


def resize_pixels(pixels: np.ndarray, new_size: int) -> np.ndarray:
    img = Image.fromarray(pixels, mode="L").resize((new_size, new_size),
                                                   Image.LANCZOS)
    return np.array(img, dtype=np.uint8)
