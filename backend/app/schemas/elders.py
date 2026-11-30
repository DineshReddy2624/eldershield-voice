"""Pydantic schemas for elder profiles and legacy/compat device pairing."""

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
    age: Optional[int] = Field(default=None, ge=1, le=130)
    date_of_birth: Optional[str] = Field(default=None, max_length=32)
    gender: Optional[str] = Field(default=None, max_length=32)
    phone_number: Optional[str] = Field(default=None, max_length=32)
    relationship_to_adult: Optional[str] = Field(default=None, max_length=64)
    address: Optional[str] = Field(default=None, max_length=255)
    medical_notes: Optional[str] = Field(default=None, max_length=2000)
    emergency_contact_name: Optional[str] = Field(default=None, max_length=120)
    emergency_contact_phone: Optional[str] = Field(default=None, max_length=32)
    sharing_enabled: bool = True

    @field_validator("display_name")
    @classmethod
    def check_display_name(cls, value: str) -> str:
        return normalize_trimmed_text(value, "display_name", min_length=2)

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str) -> str:
        return validate_timezone_name(value)


class ElderUpdateRequest(BaseModel):
    """Payload to update an existing elder profile."""

    display_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    language: Optional[LanguageCode] = None
    timezone: Optional[str] = Field(default=None, min_length=1, max_length=64)
    age: Optional[int] = Field(default=None, ge=1, le=130)
    date_of_birth: Optional[str] = Field(default=None, max_length=32)
    gender: Optional[str] = Field(default=None, max_length=32)
    phone_number: Optional[str] = Field(default=None, max_length=32)
    relationship_to_adult: Optional[str] = Field(default=None, max_length=64)
    address: Optional[str] = Field(default=None, max_length=255)
    medical_notes: Optional[str] = Field(default=None, max_length=2000)
    emergency_contact_name: Optional[str] = Field(default=None, max_length=120)
    emergency_contact_phone: Optional[str] = Field(default=None, max_length=32)
    sharing_enabled: Optional[bool] = None

    @field_validator("display_name")
    @classmethod
    def check_display_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return normalize_trimmed_text(value, "display_name", min_length=2)

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return validate_timezone_name(value)


class ElderResponse(UTCBaseModel):
    """Public elder profile representation."""

    id: int
    display_name: str
    language: LanguageCode
    timezone: str
    age: Optional[int] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    phone_number: Optional[str] = None
    relationship_to_adult: Optional[str] = None
    address: Optional[str] = None
    medical_notes: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    sharing_enabled: bool = True
    pairing_code: Optional[str] = None
    pairing_used_at: Optional[UTCDatetime] = None
    created_at: UTCDatetime
    updated_at: Optional[UTCDatetime] = None


class PairRequest(BaseModel):
    """Legacy payload to pair an elder device with a one-time pairing code."""

    pairing_code: str = Field(..., min_length=4, max_length=32, examples=["DEMO-PAIR-1001"])

    @field_validator("pairing_code")
    @classmethod
    def check_pairing_code(cls, value: str) -> str:
        return normalize_trimmed_text(value, "pairing_code", min_length=4)


class PairResponse(UTCBaseModel):
    """Response returned after pairing an elder device."""

    elder_id: int
    display_name: str
    language: LanguageCode
    timezone: str
    paired_at: UTCDatetime
    access_token: Optional[str] = None
    token_type: str = "bearer"
