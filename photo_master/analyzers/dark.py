"""Dark / underexposed image detection via mean luminance."""

from __future__ import annotations

import numpy as np


def mean_luminance(gray: np.ndarray) -> float:
    """Mean pixel intensity (0-255) of a grayscale image."""
    return float(np.mean(gray))


def is_dark(mean_luma: float, threshold: float) -> bool:
    return mean_luma < threshold
