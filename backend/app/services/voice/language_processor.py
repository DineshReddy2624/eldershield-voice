"""Transcript normalization and language/locale mapping for te, hi, ta, en."""

import re
import unicodedata
from typing import Dict, Optional, Tuple

SUPPORTED_LANGUAGES: Tuple[Dict[str, str], ...] = (
    {"code": "en", "locale": "en-IN", "name": "English", "native_name": "English"},
    {"code": "te", "locale": "te-IN", "name": "Telugu", "native_name": "తెలుగు"},
    {"code": "hi", "locale": "hi-IN", "name": "Hindi", "native_name": "हिन्दी"},
    {"code": "ta", "locale": "ta-IN", "name": "Tamil", "native_name": "தமிழ்"},
)

LOCALE_TO_LANG: Dict[str, str] = {
    "en": "en",
    "en-in": "en",
    "en-us": "en",
    "te": "te",
    "te-in": "te",
    "hi": "hi",
    "hi-in": "hi",
    "ta": "ta",
    "ta-in": "ta",
}

LANG_TO_LOCALE: Dict[str, str] = {
    "en": "en-IN",
    "te": "te-IN",
    "hi": "hi-IN",
    "ta": "ta-IN",
}


def resolve_language_code(locale_or_lang: str) -> str:
    """Normalize a BCP-47 locale or 2-letter code into one of en|te|hi|ta."""
    cleaned = (locale_or_lang or "en").strip().lower()
    return LOCALE_TO_LANG.get(cleaned, "en")


def resolve_bcp47_locale(locale_or_lang: str) -> str:
    """Return the canonical BCP-47 locale (en-IN, te-IN, hi-IN, ta-IN)."""
    return LANG_TO_LOCALE[resolve_language_code(locale_or_lang)]


def normalize_transcript(transcript: str) -> str:
    """NFC-normalize, strip zero-width chars, and normalize whitespace/punctuation while preserving Indic scripts."""
    cleaned = unicodedata.normalize("NFC", transcript or "")
    cleaned = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", cleaned)
    cleaned = cleaned.strip().lower()
    cleaned = re.sub(r"[?!.,।|]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def detect_target_language(normalized: str) -> Optional[str]:
    """Extract a requested language code when the user asks to switch languages."""
    if any(k in normalized for k in ("telugu", "తెలుగు", "तेलुगु", "தெலுங்கு")):
        return "te"
    if any(k in normalized for k in ("hindi", "हिन्दी", "हिंदी", "తెలుగు కాదు హిందీ", "ஹிந்தி")):
        return "hi"
    if any(k in normalized for k in ("tamil", "தமிழ்", "తమిళం", "तमिल")):
        return "ta"
    if any(k in normalized for k in ("english", "ఇంగ్లీష్", "अंग्रेजी", "ஆங்கிலம்")):
        return "en"
    return None
