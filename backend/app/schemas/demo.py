"""Pydantic schemas for Demo Mode simulation trigger and reset endpoints."""

from typing import Optional

from pydantic import BaseModel, Field

from app.core.time import UTCBaseModel, UTCDatetime, utcnow


class DemoTriggerSosRequest(BaseModel):
    """Payload to trigger an accelerated Demo Mode SOS simulation."""

    elder_id: Optional[int] = Field(default=None, ge=1)
    accelerated: bool = True


class DemoSimulationResponse(UTCBaseModel):
    """Response returned when starting or running a Demo Mode workflow simulation."""

    demo_mode: bool = True
    simulated: bool = True
    channel: str = Field(default="DEMO_SIMULATED", max_length=32)
    message: str = Field(..., max_length=255)
    incident_id: Optional[int] = None
    status: Optional[str] = None
    cancel_window_sec: Optional[int] = None
    contact_interval_sec: Optional[int] = None
    timestamp: UTCDatetime = Field(default_factory=utcnow)


class DemoResetResponse(UTCBaseModel):
    """Response returned after resetting Demo Mode workflow state."""

    demo_mode: bool = True
    simulated: bool = True
    reset_completed: bool = True
    elder_id: Optional[int] = None
    message: str = Field(..., max_length=255)
    timestamp: UTCDatetime = Field(default_factory=utcnow)
