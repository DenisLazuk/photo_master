"""Meme detection.

Memes are images with overlaid text and no camera EXIF. They differ from
documents in that the background is a colorful photo/illustration rather than a
bright page. Reliable meme detection needs OCR; without it we cannot
distinguish a meme from an ordinary photo, so we return False.
"""

from __future__ import annotations

# Memes usually carry a short-to-moderate amount of overlay text.
_MIN_TEXT_CHARS = 15


def is_meme(
    *,
    ocr_text_len: int,
    has_camera: bool,
    is_document: bool,
) -> bool:
    if has_camera or is_document:
        return False
    return ocr_text_len >= _MIN_TEXT_CHARS
