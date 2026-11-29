"""Pydantic schemas for SOS escalation, incident timeline, and minimal ack summaries."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.time import UTCBaseModel, UTCDatetime
from app.models.enums import IncidentStatus
from app.schemas._validators import normalize_trimmed_text


class SosTriggerRequest(BaseModel):
    """Payload to trigger a new SOS incident."""

    elder_id: int = Field(..., ge=1)
    source: Literal["button", "voice", "demo"] = "button"


class SosCancelRequest(BaseModel):
    """Optional payload when cancelling a pending SOS during the cancel window."""

    reason: Optional[str] = Field(default=None, max_length=255)


class SosAcknowledgeRequest(BaseModel):
    """Payload to acknowledge an active SOS incident from the family dashboard."""

    acknowledged_by: str = Field(..., min_length=1, max_length=120, examples=["Ananya Demo"])

    @field_validator("acknowledged_by")
    @classmethod
    def check_acknowledged_by(cls, value: str) -> str:
        return normalize_trimmed_text(value, "acknowledged_by", min_length=1)


class IncidentEventResponse(UTCBaseModel):
    """Discrete SOS escalation or notification timeline event."""

    id: int
    incident_id: int
    event: str = Field(..., max_length=64)
    contact_id: Optional[int] = None
    level: int
    channel: str = Field(..., max_length=32)
    delivery_status: str = Field(..., max_length=32)
    event_time: UTCDatetime


class SosIncidentResponse(UTCBaseModel):
    """SOS incident details including timeline and response time in seconds."""

    id: int
    elder_id: int
    status: IncidentStatus
    current_level: int
    next_escalation_at: Optional[UTCDatetime] = None
    created_at: UTCDatetime
    acknowledged_at: Optional[UTCDatetime] = None
    acknowledged_by: Optional[str] = None
    response_time_sec: Optional[float] = None
    events: List[IncidentEventResponse] = Field(default_factory=list)
    call_112_available: bool = False
    demo_mode: bool = True


class AckSummaryResponse(UTCBaseModel):
    """Minimal incident summary exposed by an acknowledgement token (no phone or full profile)."""

    incident_id: int
    status: IncidentStatus
    elder_first_name: str = Field(..., max_length=120)
    level: int = Field(..., ge=0, le=3)
    created_at: UTCDatetime


class IncidentRespondRequest(BaseModel):
    """Payload for POST /api/incidents/{id}/respond resolving explicitly to MEDICINE or CHECKIN."""

    type: Literal["MEDICINE", "CHECKIN"]
    action: Literal["TAKEN", "LATER", "SAFE"]
    elder_id: Optional[int] = Field(default=None, ge=1)
    note: Optional[str] = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def validate_type_and_action(self) -> "IncidentRespondRequest":
        if self.type == "MEDICINE" and self.action not in ("TAKEN", "LATER"):
            raise ValueError("action must be TAKEN or LATER when type is MEDICINE.")
        if self.type == "CHECKIN" and self.action != "SAFE":
            raise ValueError("action must be SAFE when type is CHECKIN.")
        return self


class IncidentRespondResponse(UTCBaseModel):
    """Response confirming a recorded elder action."""

    id: int
    action: str = Field(..., max_length=16)
    status: str = Field(..., max_length=32)
    recorded_at: UTCDatetime
