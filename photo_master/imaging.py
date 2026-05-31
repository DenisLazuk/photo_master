"""Image loading helpers shared by the analyzers.

All analyzers operate on locally cached thumbnails to keep CPU cost low.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def save_bytes(data: bytes, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


def load_gray(path: str | Path) -> np.ndarray | None:
    """Load an image as a grayscale uint8 array, or None if unreadable."""
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    return img


def load_bgr(path: str | Path) -> np.ndarray | None:
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    return img


def load_pil(path: str | Path) -> Image.Image | None:
    try:
        return Image.open(path).convert("RGB")
    except (OSError, ValueError):
        return None
