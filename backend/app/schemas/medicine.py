"""Pydantic schemas for medicines and medicine reminder responses."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.core.time import UTCBaseModel, UTCDatetime
from app.models.enums import MedicineStatus
from app.schemas._validators import normalize_trimmed_text


class MedicineCreateRequest(BaseModel):
    """Payload to create a medicine entry for an elder."""

    elder_id: Optional[int] = Field(default=None, ge=1)
    name: str = Field(..., min_length=1, max_length=120, examples=["Metformin"])
    dosage_label: str = Field(default="", max_length=120, examples=["500 mg"])
    instructions: Optional[str] = Field(default=None, max_length=500)
    active: bool = True

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str) -> str:
        return normalize_trimmed_text(value, "name", min_length=1)


class MedicineResponse(UTCBaseModel):
    """Medicine details combined with today's reminder status."""

    id: int
    elder_id: int
    name: str = Field(..., max_length=120)
    dosage_label: str = Field(..., max_length=120)
    instructions: Optional[str] = Field(default=None, max_length=500)
    active: bool
    today_status: Optional[MedicineStatus] = None
    active_log_id: Optional[int] = None
    scheduled_for: Optional[UTCDatetime] = None
    next_reminder_at: Optional[UTCDatetime] = None
    responded_at: Optional[UTCDatetime] = None


class MedicineListResponse(UTCBaseModel):
    """Collection of medicines and today's reminder state for an elder."""

    elder_id: int
    items: List[MedicineResponse] = Field(default_factory=list)


class MedicineRespondRequest(BaseModel):
    """Payload to record TAKEN or LATER for a medicine reminder."""

    action: Literal["TAKEN", "LATER"]
    medicine_log_id: Optional[int] = Field(default=None, ge=1)


class MedicineRespondResponse(UTCBaseModel):
    """Response confirming a medicine reminder update."""

    medicine_log_id: int
    medicine_id: int
    status: MedicineStatus
    responded_at: Optional[UTCDatetime] = None
    next_reminder_at: Optional[UTCDatetime] = None
    retry_count: int = 0
