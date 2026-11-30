"""Pydantic schemas for medicine and daily check-in schedules."""

from datetime import date
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.time import UTCBaseModel, UTCDatetime
from app.models.enums import RecurrenceType, ScheduleKind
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
    recurrence_type: RecurrenceType = RecurrenceType.DAILY
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=500)
    confirm_overlap: bool = False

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
        if self.recurrence_type == RecurrenceType.DATE_RANGE:
            if self.start_date is None or self.end_date is None:
                raise ValueError("start_date and end_date are required when recurrence_type is DATE_RANGE.")
            if self.end_date < self.start_date:
                raise ValueError("end_date must be on or after start_date.")
        return self


class ScheduleUpdateRequest(BaseModel):
    """Payload to update an existing MEDICINE or CHECKIN schedule independently."""

    medicine_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    dosage_label: Optional[str] = Field(default=None, max_length=120)
    scheduled_time: Optional[str] = Field(default=None, min_length=5, max_length=5, examples=["08:00"])
    timezone: Optional[str] = Field(default=None, min_length=1, max_length=64)
    enabled: Optional[bool] = None
    recurrence_type: Optional[RecurrenceType] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=500)
    confirm_overlap: bool = False

    @field_validator("scheduled_time")
    @classmethod
    def check_scheduled_time(cls, value: Optional[str]) -> Optional[str]:
        return validate_hh_mm(value) if value is not None else None

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: Optional[str]) -> Optional[str]:
        return validate_timezone_name(value) if value is not None else None

    @model_validator(mode="after")
    def check_date_range(self) -> "ScheduleUpdateRequest":
        if self.start_date is not None and self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        return self


class ScheduleResponse(UTCBaseModel):
    """Schedule representation with per-schedule today status, recurrence, and delivery telemetry."""

    id: int
    elder_id: int
    kind: ScheduleKind
    medicine_id: Optional[int] = None
    medicine_name: Optional[str] = None
    dosage_label: Optional[str] = None
    scheduled_time: str
    timezone: str
    enabled: bool
    recurrence_type: RecurrenceType = RecurrenceType.DAILY
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    notes: Optional[str] = None
    completed_at: Optional[UTCDatetime] = None
    today_status: Optional[str] = None
    active_log_id: Optional[int] = None
    delivery_status: Optional[str] = None
    response_method: Optional[str] = None
    retry_count: Optional[int] = None
    attempt_count: Optional[int] = None
    missed_count: Optional[int] = None
    last_attempt_at: Optional[UTCDatetime] = None
    displayed_at: Optional[UTCDatetime] = None
    acknowledged_at: Optional[UTCDatetime] = None
    delivery_event_id: Optional[str] = None
    next_reminder_at: Optional[UTCDatetime] = None
    deferred_until: Optional[UTCDatetime] = None
    responded_at: Optional[UTCDatetime] = None
