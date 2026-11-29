"""Pydantic schemas for medicines and medicine reminder responses."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.core.time import UTCBaseModel, UTCDatetime
from app.models.enums import MedicineStatus
from app.schemas._validators import normalize_trimmed_text

DeliveryStatus = Literal[
    "scheduled",
    "triggered",
    "delivered_to_active_session",
    "notification_permission_denied",
    "speech_started",
    "speech_completed",
    "acknowledged",
    "missed",
    "deferred",
    "failed",
]


class MedicineCreateRequest(BaseModel):
    """Payload to create a medicine entry for an elder."""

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
    delivery_status: Optional[str] = None
    response_method: Optional[str] = None
    retry_count: Optional[int] = None
    triggered_at: Optional[UTCDatetime] = None
    deferred_until: Optional[UTCDatetime] = None
    scheduled_for: Optional[UTCDatetime] = None
    next_reminder_at: Optional[UTCDatetime] = None
    responded_at: Optional[UTCDatetime] = None


class MedicineListResponse(UTCBaseModel):
    """Collection of medicines and today's reminder state for an elder."""

    elder_id: int
    items: List[MedicineResponse]


class MedicineRespondRequest(BaseModel):
    """Payload to record TAKEN or LATER for a due medicine reminder."""

    medicine_log_id: Optional[int] = Field(default=None, ge=1)
    action: Literal["TAKEN", "LATER"]
    response_method: Literal["voice", "touch"] = "touch"


class MedicineRespondResponse(UTCBaseModel):
    """Updated medicine log state after elder response."""

    medicine_log_id: int
    medicine_id: int
    elder_id: int
    status: MedicineStatus
    delivery_status: str = "acknowledged"
    response_method: Optional[str] = None
    responded_at: Optional[UTCDatetime] = None
    deferred_until: Optional[UTCDatetime] = None
    next_reminder_at: Optional[UTCDatetime] = None
    retry_count: int


class MedicineDeliveryUpdateRequest(BaseModel):
    """Payload from active Elder session reporting reminder delivery/speech state."""

    delivery_status: DeliveryStatus
