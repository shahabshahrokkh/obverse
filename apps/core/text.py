"""
Persian/Arabic text normalization utilities.

Used for search indexing (Section 10) and input normalization.
"""

import re
import unicodedata  # Mapping tables for digit normalization

_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

# Arabic ↔ Persian character normalization
_ARABIC_TO_PERSIAN = str.maketrans(
    {
        "ي": "ی",  # Arabic yeh → Persian yeh
        "ك": "ک",  # Arabic kaf → Persian kaf
        "ؤ": "و",  # Arabic waw with hamza
        "ة": "ه",  # Arabic teh marbuta → heh
    }
)

# Diacritics (tashkil) regex — Arabic diacritical marks
_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670]")

# Kashida (tatweel) character
_KASHIDA = "\u0640"

# Zero-width characters
_ZERO_WIDTH_RE = re.compile(r"[\u200B-\u200F\u202A-\u202E\u2060\uFEFF]")

# Multiple whitespace
_MULTI_SPACE_RE = re.compile(r"\s+")


def normalize_digits(text: str) -> str:
    """Convert Persian/Arabic digits to Latin digits."""
    return text.translate(_PERSIAN_DIGITS).translate(_ARABIC_DIGITS)


def normalize_persian(text: str) -> str:
    """
    Full Persian text normalization for search indexing:
    - Arabic → Persian character mapping (ي→ی, ك→ک)
    - Persian/Arabic digits → Latin
    - Remove diacritics (tashkil/harakat)
    - Remove kashida (tatweel)
    - Normalize half-space (ZWNJ) to regular space
    - Remove zero-width characters
    - Collapse multiple spaces
    - Lowercase Latin characters
    - Strip
    """
    if not text:
        return ""

    # NFC normalization first
    text = unicodedata.normalize("NFC", text)

    # Arabic → Persian characters
    text = text.translate(_ARABIC_TO_PERSIAN)

    # Digits
    text = normalize_digits(text)

    # Remove diacritics
    text = _DIACRITICS_RE.sub("", text)

    # Remove kashida
    text = text.replace(_KASHIDA, "")

    # Normalize half-space (ZWNJ \u200C) to space
    text = text.replace("\u200c", " ")

    # Remove other zero-width chars
    text = _ZERO_WIDTH_RE.sub("", text)

    # Collapse whitespace
    text = _MULTI_SPACE_RE.sub(" ", text)

    # Lowercase Latin
    text = text.lower()

    return text.strip()
