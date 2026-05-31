"""Optional OCR support.

OCR requires the optional ``pytesseract`` package and the external Tesseract
binary. When unavailable, ``ocr_available()`` returns False and callers fall
back to heuristics that do not depend on text extraction.
"""

from __future__ import annotations

from PIL import Image

try:  # pragma: no cover - import guard
    import pytesseract

    _PYTESSERACT_IMPORTED = True
except ImportError:  # pragma: no cover - optional dep
    pytesseract = None  # type: ignore[assignment]
    _PYTESSERACT_IMPORTED = False

_binary_checked = False
_binary_ok = False


def ocr_available() -> bool:
    """True if both the python package and the Tesseract binary are present."""
    global _binary_checked, _binary_ok
    if not _PYTESSERACT_IMPORTED:
        return False
    if not _binary_checked:
        _binary_checked = True
        try:
            pytesseract.get_tesseract_version()
            _binary_ok = True
        except Exception:  # noqa: BLE001 - binary missing / misconfigured
            _binary_ok = False
    return _binary_ok


def extract_text(image: Image.Image) -> str:
    """Return OCR text, or empty string if OCR is unavailable."""
    if not ocr_available():
        return ""
    try:
        return pytesseract.image_to_string(image)
    except Exception:  # noqa: BLE001
        return ""
