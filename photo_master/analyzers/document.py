"""Document detection.

Documents (scans, receipts, photographed papers) tend to have a bright,
low-saturation background and dense text. When OCR is unavailable we fall back
to a brightness + low-color heuristic.
"""

from __future__ import annotations

import cv2
import numpy as np

# A document page is mostly bright and nearly colorless.
_BRIGHT_FRACTION = 0.55
_BRIGHT_LEVEL = 180
_MAX_MEAN_SATURATION = 35.0

# With OCR, this many characters strongly implies a document.
_DOC_TEXT_CHARS = 200


def _bright_low_color(bgr: np.ndarray) -> bool:
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    saturation = hsv[:, :, 1]
    value = hsv[:, :, 2]
    bright_fraction = float(np.mean(value > _BRIGHT_LEVEL))
    mean_sat = float(np.mean(saturation))
    return bright_fraction >= _BRIGHT_FRACTION and mean_sat <= _MAX_MEAN_SATURATION


def is_document(bgr: np.ndarray | None, ocr_text_len: int) -> bool:
    if ocr_text_len >= _DOC_TEXT_CHARS:
        return True
    if bgr is None:
        return False
    return _bright_low_color(bgr)
