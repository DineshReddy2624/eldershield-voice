"""Voice intent interpretation stub and service-layer confidence/context enforcement."""

from dataclasses import dataclass
import logging
from typing import Dict

from app.config import Settings
from app.schemas.voice import VoiceInterpretRequest, VoiceInterpretResponse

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


_INTENT_PHRASES: Dict[str, tuple[str, ...]] = {
    "SOS": (
        "help",
        "sos",
        "emergency",
        "kapadandi",
        "kaapadandi",
        "kapad",
        "కాపాడండి",
        "సహాయం",
        "sahayam",
        "madad",
        "मदद",
        "bachao",
        "बचाओ",
        "udavi",
        "உதவி",
        "காப்பாற்றுங்கள்",
    ),
    "CANCEL": (
        "cancel",
        "stop",
        "raddu",
        "రద్దు",
        "ఆపండి",
        "radd",
        "रद्द",
        "रोको",
        "rathu",
        "ரத்து",
    ),
    "TAKEN": (
        "taken",
        "yes",
        "teesukunnanu",
        "vesukunnanu",
        "తీసుకున్నాను",
        "వేసుకున్నాను",
        "le li",
        "ले ली",
        "eduthen",
        "எடுத்தேன்",
    ),
    "LATER": (
        "later",
        "tarvata",
        "తర్వాత",
        "baad mein",
        "बाद में",
        "piragu",
        "பிறகு",
    ),
    "SAFE": (
        "safe",
        "fine",
        "kshemanga",
        "bagunnanu",
        "క్షేమంగా",
        "బాగున్నాను",
        "surakshit",
        "सुरक्षित",
        "ठीक हूँ",
        "nalam",
        "நலமாக",
    ),
}


def interpret(
    transcript: str, locale: str, context: str, confidence: float
) -> IntentResult:
    """Multilingual phrase-matching intent engine for te-IN, hi-IN, ta-IN, en-IN."""
    _ = locale
    normalized = transcript.strip().lower()
    allowed = _CONTEXT_ALLOWED_INTENTS.get(context, _CONTEXT_ALLOWED_INTENTS["NONE"])

    for intent_name, phrases in _INTENT_PHRASES.items():
        if intent_name not in allowed:
            continue
        if any(phrase in normalized for phrase in phrases):
            return IntentResult(
                intent=intent_name,
                confidence=confidence,
                spoken_reply_key=_DEFAULT_REPLY_KEYS[intent_name],
            )

    return IntentResult(
        intent="UNKNOWN",
        confidence=confidence,
        spoken_reply_key="voice.unknown",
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
