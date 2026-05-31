"""Blur detection via variance of the Laplacian.

A sharp image has high-frequency edges, producing a high Laplacian variance.
A blurry image is smooth, producing a low variance.
"""

from __future__ import annotations

import cv2
import numpy as np


def blur_variance(gray: np.ndarray) -> float:
    """Return the variance of the Laplacian of a grayscale image."""
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def is_blurry(blur_var: float, threshold: float) -> bool:
    return blur_var < threshold
