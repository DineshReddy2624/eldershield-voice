"""Pydantic schemas for daily safety check-ins."""

from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.core.time import UTCBaseModel, UTCDatetime
from app.models.enums import CheckinStatus


class CheckinStatusResponse(UTCBaseModel):
    """Today's daily safety check-in state for an elder."""

    id: Optional[int] = None
    elder_id: int
    scheduled_for: Optional[UTCDatetime] = None
    status: Literal["PENDING", "SAFE", "UNCONFIRMED", "NOT_SCHEDULED"]
    status_label: str = Field(..., max_length=120)
    responded_at: Optional[UTCDatetime] = None
    reminder_count: int = 0
    next_reminder_at: Optional[UTCDatetime] = None


class CheckinRespondRequest(BaseModel):
    """Payload to confirm safety during a daily check-in."""

    elder_id: Optional[int] = Field(default=None, ge=1)
    action: Literal["SAFE"] = "SAFE"


class CheckinRespondResponse(UTCBaseModel):
    """Response confirming a recorded daily safety check-in."""

    checkin_id: int
    elder_id: int
    status: CheckinStatus
    status_label: str = Field(..., max_length=120)
    responded_at: UTCDatetime
