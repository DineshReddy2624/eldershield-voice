"""Multilingual voice intent interpretation and confidence/context enforcement."""

from dataclasses import dataclass
import logging
from typing import Dict

from app.config import Settings
from app.schemas.voice import VoiceInterpretRequest, VoiceInterpretResponse
from app.services.voice.intent_engine import match_intent

logger = logging.getLogger("eldershield.voice")

_DEFAULT_REPLY_KEYS: Dict[str, str] = {
    "SOS": "voice.sos",
    "HELP": "voice.help",
    "TAKEN": "voice.taken",
    "LATER": "voice.later",
    "SAFE": "voice.safe",
    "CANCEL": "voice.cancel",
    "UNKNOWN": "voice.unknown",
}

_CONTEXT_ALLOWED_INTENTS: Dict[str, frozenset[str]] = {
    "NONE": frozenset({"SOS", "HELP", "UNKNOWN"}),
    "MEDICINE_PROMPT": frozenset({"SOS", "HELP", "TAKEN", "LATER", "UNKNOWN"}),
    "CHECKIN_PROMPT": frozenset({"SOS", "HELP", "SAFE", "UNKNOWN"}),
    "SOS_CANCEL_WINDOW": frozenset({"SOS", "HELP", "CANCEL", "UNKNOWN"}),
}


@dataclass(frozen=True)
class IntentResult:
    """Result returned by the multilingual phrase-matching intent engine."""

    intent: str
    confidence: float
    spoken_reply_key: str


def interpret(
    transcript: str, locale: str, context: str, confidence: float
) -> IntentResult:
    """Evaluate transcript using local multilingual phrase matching (no external AI APIs)."""
    _ = context
    matched = match_intent(transcript=transcript, locale=locale, base_confidence=confidence)
    if matched.intent not in _DEFAULT_REPLY_KEYS:
        return IntentResult(
            intent="UNKNOWN",
            confidence=confidence,
            spoken_reply_key="voice.unknown",
        )
    return IntentResult(
        intent=matched.intent,
        confidence=matched.confidence,
        spoken_reply_key=_DEFAULT_REPLY_KEYS[matched.intent],
    )


def interpret_voice_command(
    payload: VoiceInterpretRequest,
    settings: Settings,
) -> VoiceInterpretResponse:
    """
    Run intent interpretation and enforce confidence threshold + context gating.

    Never stores or logs raw speech transcripts or audio.
    """
    raw = interpret(
        payload.transcript,
        payload.locale,
        payload.context,
        payload.confidence,
    )
    effective_confidence = min(payload.confidence, raw.confidence)
    final_intent = raw.intent.strip().upper()

    if effective_confidence < settings.voice_confidence_threshold:
        final_intent = "UNKNOWN"

    allowed = _CONTEXT_ALLOWED_INTENTS.get(payload.context, _CONTEXT_ALLOWED_INTENTS["NONE"])
    if final_intent not in allowed:
        final_intent = "UNKNOWN"

    if final_intent not in _DEFAULT_REPLY_KEYS:
        final_intent = "UNKNOWN"

    reply_key = (
        "voice.unknown"
        if final_intent == "UNKNOWN"
        else (raw.spoken_reply_key or _DEFAULT_REPLY_KEYS[final_intent])
    )

    logger.info(
        "Voice intent evaluated: intent=%s locale=%s confidence=%.2f",
        final_intent,
        payload.locale,
        effective_confidence,
    )
    return VoiceInterpretResponse(
        intent=final_intent,  # type: ignore[arg-type]
        confidence=effective_confidence,
        spoken_reply_key=reply_key,
    )
