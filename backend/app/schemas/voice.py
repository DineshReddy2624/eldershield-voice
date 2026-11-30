"""Pydantic schemas for multilingual voice intent interpretation and assistant commands."""

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.core.time import UTCBaseModel, UTCDatetime
from app.schemas._validators import normalize_trimmed_text

SupportedLocale = Literal["te-IN", "hi-IN", "ta-IN", "en-IN"]
VoiceContext = Literal["NONE", "MEDICINE_PROMPT", "CHECKIN_PROMPT", "SOS_CANCEL_WINDOW"]
VoiceIntent = Literal["SOS", "HELP", "TAKEN", "LATER", "SAFE", "CANCEL", "UNKNOWN"]
ActiveQuestionType = Literal[
    "MEDICINE_PROMPT",
    "CHECKIN_PROMPT",
    "TAKEN_CONFIRM",
    "LATER_CONFIRM",
    "SOS_CONFIRM",
]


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


class VoiceCommandRequest(BaseModel):
    """Full voice assistant command payload connected to backend operations."""

    transcript: str = Field(..., min_length=1, max_length=500)
    locale: SupportedLocale = "en-IN"
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    elder_id: Optional[int] = Field(default=None, ge=1)
    active_medicine_log_id: Optional[int] = Field(default=None, ge=1)
    active_question: Optional[ActiveQuestionType] = None
    client_request_id: Optional[str] = Field(default=None, min_length=8, max_length=64)

    @field_validator("transcript")
    @classmethod
    def check_transcript(cls, value: str) -> str:
        return normalize_trimmed_text(value, "transcript", min_length=1)


class VoiceCommandResponse(BaseModel):
    """Full voice assistant response with spoken text, state, and backend action result."""

    intent: str
    category: Optional[str] = None
    confidence: float
    state: str
    reply_text: str
    speech_rate: str = "normal"
    language: str
    requires_confirmation: bool = False
    needs_clarification: bool = False
    pending_action: Optional[str] = None
    navigation_target: Optional[str] = None
    action_result: Optional[Dict[str, Any]] = None


class VoiceActionRequest(BaseModel):
    """Optional elder_id for confirm/cancel/reset voice session calls."""

    elder_id: Optional[int] = Field(default=None, ge=1)


class VoiceSessionResponse(UTCBaseModel):
    """Current multi-turn voice conversation state."""

    elder_id: int
    state: str
    pending_action: Optional[str] = None
    pending_medicine_name: Optional[str] = None
    speech_rate: str
    last_intent: str
    updated_at: UTCDatetime


class VoiceLanguageInfo(BaseModel):
    """Supported voice assistant language metadata."""

    code: str
    locale: str
    name: str
    native_name: str
    browser_note: str


class VoiceLanguagesResponse(BaseModel):
    """List of supported languages for speech recognition and synthesis."""

    languages: List[VoiceLanguageInfo]


class VoiceTranscribeResponse(BaseModel):
    """Output of local offline speech-to-text transcription."""

    text: str
    detected_language: str
    language_probability: float
    processing_time_ms: int
    provider: str


class VoiceSynthesizeRequest(BaseModel):
    """Request payload for local offline text-to-speech synthesis."""

    text: str = Field(..., min_length=1, max_length=1000)
    language: str = Field(default="en", min_length=2, max_length=16)
    elder_id: Optional[int] = Field(default=None, ge=1)
