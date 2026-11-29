"""Pydantic schemas for medicine and daily check-in schedules."""

from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.time import UTCBaseModel, UTCDatetime
from app.models.enums import ScheduleKind
from app.schemas._validators import validate_hh_mm, validate_timezone_name


class ScheduleCreateRequest(BaseModel):
    """Payload to create a MEDICINE or CHECKIN schedule."""

    kind: ScheduleKind
    medicine_id: Optional[int] = Field(default=None, ge=1)
    medicine_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    dosage_label: str = Field(default="", max_length=120)
    scheduled_time: str = Field(..., min_length=5, max_length=5, examples=["08:00"])
    timezone: str = Field(default="Asia/Kolkata", min_length=1, max_length=64)
    enabled: bool = True

    @field_validator("scheduled_time")
    @classmethod
    def check_scheduled_time(cls, value: str) -> str:
        return validate_hh_mm(value)

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str) -> str:
        return validate_timezone_name(value)

    @model_validator(mode="after")
    def check_medicine_binding(self) -> "ScheduleCreateRequest":
        if self.kind == ScheduleKind.MEDICINE and self.medicine_id is None and not (self.medicine_name and self.medicine_name.strip()):
            raise ValueError("medicine_id or medicine_name is required when schedule kind is MEDICINE.")
        if self.kind == ScheduleKind.CHECKIN and self.medicine_id is not None:
            raise ValueError("medicine_id must be omitted when schedule kind is CHECKIN.")
        return self


class ScheduleResponse(UTCBaseModel):
    """Schedule representation with per-schedule today status and delivery telemetry."""

    id: int
    elder_id: int
    kind: ScheduleKind
    medicine_id: Optional[int] = None
    medicine_name: Optional[str] = None
    scheduled_time: str
    timezone: str
    enabled: bool
    today_status: Optional[str] = None
    active_log_id: Optional[int] = None
    delivery_status: Optional[str] = None
    response_method: Optional[str] = None
    retry_count: Optional[int] = None
    deferred_until: Optional[UTCDatetime] = None
    responded_at: Optional[UTCDatetime] = None
