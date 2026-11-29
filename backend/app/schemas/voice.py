"""Pydantic schemas for deterministic multilingual voice intent interpretation."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.time import UTCBaseModel
from app.schemas._validators import normalize_trimmed_text

SupportedLocale = Literal["te-IN", "hi-IN", "ta-IN", "en-IN"]
VoiceContext = Literal["NONE", "MEDICINE_PROMPT", "CHECKIN_PROMPT", "SOS_CANCEL_WINDOW"]
VoiceIntent = Literal["SOS", "HELP", "TAKEN", "LATER", "SAFE", "CANCEL", "UNKNOWN"]


class VoiceInterpretRequest(BaseModel):
    """Payload containing browser speech transcript, locale, context, and confidence."""

    transcript: str = Field(..., min_length=1, max_length=500)
    locale: SupportedLocale = "en-IN"
    context: VoiceContext = "NONE"
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)

    @field_validator("transcript")
    @classmethod
    def check_transcript(cls, value: str) -> str:
        return normalize_trimmed_text(value, "transcript", min_length=1)

    @field_validator("context", mode="before")
    @classmethod
    def normalize_context(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip().upper()
            if cleaned in ("", "HOME"):
                return "NONE"
            return cleaned
        return value


class VoiceInterpretResponse(UTCBaseModel):
    """Interpreted intent and spoken confirmation key (with UNKNOWN safe fallback)."""

    intent: VoiceIntent
    confidence: float = Field(..., ge=0.0, le=1.0)
    spoken_reply_key: str = Field(..., min_length=1, max_length=120)
