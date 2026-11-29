"""Pydantic schemas for priority 1-3 emergency family contacts."""

from typing import List

from pydantic import BaseModel, Field, field_validator

from app.core.time import UTCBaseModel
from app.models.enums import LanguageCode
from app.schemas._validators import normalize_trimmed_text, validate_phone_number


class ContactUpsertRequest(BaseModel):
    """Payload to add or update a priority 1-3 emergency contact for an elder."""

    name: str = Field(..., min_length=1, max_length=120, examples=["Ananya Demo"])
    phone: str = Field(..., min_length=7, max_length=32, examples=["+91 00000 00001"])
    priority: int = Field(..., ge=1, le=3, examples=[1])
    preferred_language: LanguageCode = LanguageCode.EN
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str) -> str:
        return normalize_trimmed_text(value, "name", min_length=1)

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str) -> str:
        return validate_phone_number(value)


class ContactsBatchUpsertRequest(BaseModel):
    """Batch payload to upsert up to three priority contacts at once."""

    contacts: List[ContactUpsertRequest] = Field(..., min_length=1, max_length=3)


class ContactResponse(UTCBaseModel):
    """Family contact representation."""

    id: int
    elder_id: int
    name: str
    phone: str
    priority: int
    preferred_language: LanguageCode
    enabled: bool
