"""Pydantic schema for Server-Sent Events (SSE) envelopes."""

from typing import Any, Dict

from pydantic import Field

from app.core.time import UTCBaseModel, UTCDatetime, utcnow


class SSEEventEnvelope(UTCBaseModel):
    """Standard live event envelope pushed over /api/stream/{elder_id}."""

    type: str = Field(..., min_length=1, max_length=64)
    payload: Dict[str, Any] = Field(default_factory=dict)
    ts: UTCDatetime = Field(default_factory=utcnow)
