"""Shared field validation helpers for ElderShield Voice Pydantic v2 schemas."""

import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9 \-]{5,24}[0-9]$")
HH_MM_PATTERN = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def normalize_trimmed_text(value: str, field_name: str, min_length: int = 1) -> str:
    """Trim whitespace and enforce minimum non-whitespace length."""
    cleaned = value.strip()
    if len(cleaned) < min_length:
        raise ValueError(f"{field_name} must be at least {min_length} characters.")
    return cleaned


def validate_phone_number(value: str) -> str:
    """Validate and normalize demo/E.164 phone numbers containing 7 to 15 digits."""
    cleaned = " ".join(value.strip().split())
    if not PHONE_PATTERN.match(cleaned):
        raise ValueError(
            "Phone number must contain only digits, optional leading '+', spaces, or hyphens."
        )
    digits = [ch for ch in cleaned if ch.isdigit()]
    if not (7 <= len(digits) <= 15):
        raise ValueError("Phone number must contain between 7 and 15 digits.")
    return cleaned


def validate_timezone_name(value: str) -> str:
    """Validate an IANA timezone name using Python's zoneinfo."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Timezone must not be empty.")
    try:
        ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise ValueError(f"Unknown timezone '{cleaned}'. Expected an IANA timezone such as 'Asia/Kolkata'.") from exc
    return cleaned


def validate_hh_mm(value: str) -> str:
    """Validate 24-hour HH:MM time format."""
    cleaned = value.strip()
    if not HH_MM_PATTERN.match(cleaned):
        raise ValueError("scheduled_time must be in 24-hour HH:MM format (00:00 to 23:59).")
    return cleaned
