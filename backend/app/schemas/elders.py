"""Pydantic schemas for elder profiles and device pairing."""

from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.core.time import UTCBaseModel, UTCDatetime
from app.models.enums import LanguageCode
from app.schemas._validators import normalize_trimmed_text, validate_timezone_name


class ElderCreateRequest(BaseModel):
    """Payload to create a new elder profile."""

    display_name: str = Field(..., min_length=2, max_length=120, examples=["Lakshmi Devi"])
    language: LanguageCode = LanguageCode.EN
    timezone: str = Field(default="Asia/Kolkata", min_length=1, max_length=64)

    @field_validator("display_name")
    @classmethod
    def check_display_name(cls, value: str) -> str:
        return normalize_trimmed_text(value, "display_name", min_length=2)

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str) -> str:
        return validate_timezone_name(value)


class ElderResponse(UTCBaseModel):
    """Public elder profile representation."""

    id: int
    display_name: str
    language: LanguageCode
    timezone: str
    pairing_code: Optional[str] = None
    pairing_used_at: Optional[UTCDatetime] = None
    created_at: UTCDatetime


class PairRequest(BaseModel):
    """Payload to pair an elder device with a one-time pairing code."""

    pairing_code: str = Field(..., min_length=4, max_length=32, examples=["DEMO-PAIR-1001"])

    @field_validator("pairing_code")
    @classmethod
    def check_pairing_code(cls, value: str) -> str:
        return normalize_trimmed_text(value, "pairing_code", min_length=4)


class PairResponse(UTCBaseModel):
    """Response returned after successfully pairing an elder device."""

    elder_id: int
    display_name: str
    language: LanguageCode
    timezone: str
    paired_at: UTCDatetime
