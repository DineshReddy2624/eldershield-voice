"""Voice transcript interpretation endpoint."""

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.schemas.voice import VoiceInterpretRequest, VoiceInterpretResponse
from app.services.intent import interpret_voice_command

router = APIRouter(prefix="/api/voice", tags=["Voice"])


@router.post("/interpret", response_model=VoiceInterpretResponse)
def interpret_voice(
    payload: VoiceInterpretRequest,
    settings: Settings = Depends(get_settings),
) -> VoiceInterpretResponse:
    """Interpret transcript, locale, and context into a gated intent without side effects."""
    return interpret_voice_command(payload=payload, settings=settings)
