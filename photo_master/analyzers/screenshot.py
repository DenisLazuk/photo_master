"""Screenshot detection.

Screenshots typically have no camera EXIF (no make/model), a filename hinting
at a screen capture, and/or an aspect ratio matching common device screens.
"""

from __future__ import annotations

import re

_NAME_RE = re.compile(r"(screen ?shot|screen ?capture|снимок экрана)", re.IGNORECASE)

# Common screen aspect ratios (w:h), checked in both orientations.
_SCREEN_RATIOS = (
    16 / 9,
    16 / 10,
    9 / 16,
    9 / 19.5,  # modern phones
    9 / 20,
    3 / 2,
    4 / 3,
)
_RATIO_TOLERANCE = 0.02


def _ratio_matches_screen(width: int, height: int) -> bool:
    if not width or not height:
        return False
    ratio = width / height
    return any(abs(ratio - r) <= _RATIO_TOLERANCE for r in _SCREEN_RATIOS)


def is_screenshot(
    *,
    file_name: str | None,
    make: str | None,
    model: str | None,
    width: int,
    height: int,
) -> bool:
    if file_name and _NAME_RE.search(file_name):
        return True
    has_camera = bool((make or "").strip() or (model or "").strip())
    if has_camera:
        return False
    # No camera EXIF and a screen-like aspect ratio.
    return _ratio_matches_screen(width, height)
