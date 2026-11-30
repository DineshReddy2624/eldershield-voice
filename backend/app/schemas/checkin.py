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
    help_requested: bool = False


class CheckinRespondRequest(BaseModel):
    """Payload to confirm safety or report concern during a daily check-in."""

    elder_id: Optional[int] = Field(default=None, ge=1)
    action: Literal["SAFE", "NOT_SAFE", "NEED_HELP"] = "SAFE"
    response_method: Literal["manual", "voice"] = "manual"
    original_transcript: Optional[str] = Field(default=None, max_length=500)


class CheckinRespondResponse(UTCBaseModel):
    """Response confirming a recorded daily safety check-in."""

    checkin_id: int
    elder_id: int
    status: CheckinStatus
    status_label: str = Field(..., max_length=120)
    responded_at: UTCDatetime
    help_requested: bool = False
    notification_created: bool = False
