"""Voice transcript interpretation and full voice assistant command endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.deps import get_optional_elder_device
from app.database.session import get_db
from app.models import ElderDevice, User
from app.schemas.voice import (
    VoiceActionRequest,
    VoiceCommandRequest,
    VoiceCommandResponse,
    VoiceInterpretRequest,
    VoiceInterpretResponse,
    VoiceLanguageInfo,
    VoiceLanguagesResponse,
    VoiceSessionResponse,
    VoiceSynthesizeRequest,
    VoiceTranscribeResponse,
)
from app.services.elder_service import (
    get_optional_current_user,
    resolve_query_elder_access,
)
from app.services.intent import interpret_voice_command
from app.services.voice.command_dispatcher import (
    cancel_pending_voice_action,
    confirm_pending_voice_action,
    process_voice_command,
)
from app.services.voice.conversation_manager import (
    get_voice_session,
    reset_voice_session,
)
from app.services.voice.diagnostics import (
    VoiceDiagnosticEvent,
    list_voice_diagnostics,
    record_voice_diagnostic,
)
from app.services.voice.language_processor import SUPPORTED_LANGUAGES
from app.services.voice.local_engines import (
    get_voice_memory_status,
    synthesize_local,
    transcribe_local,
    unload_voice_models,
)
from app.services.voice.providers import get_provider_capabilities

router = APIRouter(prefix="/api/voice", tags=["Voice"])


@router.post("/interpret", response_model=VoiceInterpretResponse)
def interpret_voice(
    payload: VoiceInterpretRequest,
    settings: Settings = Depends(get_settings),
) -> VoiceInterpretResponse:
    """Interpret transcript, locale, and context into a gated intent without side effects."""
    return interpret_voice_command(payload=payload, settings=settings)


@router.post("/command", response_model=VoiceCommandResponse)
def voice_command(
    payload: VoiceCommandRequest,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VoiceCommandResponse:
    """Process a spoken command through intent matching, conversation state, and real backend actions."""
    elder = resolve_query_elder_access(
        elder_id=payload.elder_id, user=user, db=db, settings=settings, device=device
    )
    return process_voice_command(
        payload=payload,
        elder=elder,
        user=user,
        device=device,
        db=db,
        settings=settings,
    )


@router.post("/confirm", response_model=VoiceCommandResponse)
def voice_confirm(
    payload: VoiceActionRequest | None = None,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VoiceCommandResponse:
    """Confirm the pending voice assistant action."""
    elder = resolve_query_elder_access(
        elder_id=payload.elder_id if payload else None,
        user=user,
        db=db,
        settings=settings,
        device=device,
    )
    return confirm_pending_voice_action(
        elder=elder, user=user, device=device, db=db, settings=settings
    )


@router.post("/cancel", response_model=VoiceCommandResponse)
def voice_cancel(
    payload: VoiceActionRequest | None = None,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VoiceCommandResponse:
    """Cancel a pending voice confirmation or active SOS in the cancel window."""
    elder = resolve_query_elder_access(
        elder_id=payload.elder_id if payload else None,
        user=user,
        db=db,
        settings=settings,
        device=device,
    )
    return cancel_pending_voice_action(
        elder=elder, user=user, device=device, db=db, settings=settings
    )


@router.get("/languages", response_model=VoiceLanguagesResponse)
def voice_languages() -> VoiceLanguagesResponse:
    """Return supported regional languages and browser speech notes."""
    return VoiceLanguagesResponse(
        languages=[
            VoiceLanguageInfo(
                **item,
                browser_note="Uses browser Web Speech API / SpeechSynthesis when available on the device.",
            )
            for item in SUPPORTED_LANGUAGES
        ]
    )


@router.get("/session", response_model=VoiceSessionResponse)
def voice_session(
    elder_id: Optional[int] = Query(default=None, ge=1),
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VoiceSessionResponse:
    """Return the current voice conversation state for an elder."""
    elder = resolve_query_elder_access(
        elder_id=elder_id, user=user, db=db, settings=settings, device=device
    )
    scope = f"device:{device.id}" if device else (f"user:{user.id}" if user else "demo")
    session = get_voice_session(scope, elder.id)
    return VoiceSessionResponse(
        elder_id=session.elder_id,
        state=session.state,
        pending_action=session.pending_action,
        pending_medicine_name=session.pending_medicine_name,
        speech_rate=session.speech_rate,
        last_intent=session.last_intent,
        updated_at=session.updated_at,
    )


@router.post("/session/reset", response_model=VoiceSessionResponse)
def voice_session_reset(
    payload: VoiceActionRequest | None = None,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VoiceSessionResponse:
    """Reset the voice conversation state back to IDLE."""
    elder = resolve_query_elder_access(
        elder_id=payload.elder_id if payload else None,
        user=user,
        db=db,
        settings=settings,
        device=device,
    )
    scope = f"device:{device.id}" if device else (f"user:{user.id}" if user else "demo")
    session = reset_voice_session(scope, elder.id)
    return VoiceSessionResponse(
        elder_id=session.elder_id,
        state=session.state,
        pending_action=session.pending_action,
        pending_medicine_name=session.pending_medicine_name,
        speech_rate=session.speech_rate,
        last_intent=session.last_intent,
        updated_at=session.updated_at,
    )


@router.get("/providers")
def list_voice_providers():
    """Report modular ASR/TTS provider interfaces and truthful local availability."""
    return get_provider_capabilities()


@router.get("/memory")
def voice_memory_status():
    """Report loaded local speech models and process/system RAM usage."""
    return get_voice_memory_status()


@router.post("/models/unload")
def voice_unload_models(
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Unload cached ASR/TTS models to reclaim memory."""
    resolve_query_elder_access(
        elder_id=None, user=user, db=db, settings=settings, device=device
    )
    return unload_voice_models()


@router.post("/transcribe", response_model=VoiceTranscribeResponse)
async def voice_transcribe(
    file: UploadFile = File(...),
    language: Optional[str] = Form(default=None),
    elder_id: Optional[int] = Form(default=None),
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VoiceTranscribeResponse:
    """Transcribe uploaded audio using local offline ASR (requires valid elder access)."""
    resolve_query_elder_access(
        elder_id=elder_id, user=user, db=db, settings=settings, device=device
    )
    audio_bytes = await file.read()
    result = transcribe_local(
        audio_bytes=audio_bytes,
        filename=file.filename or "audio.wav",
        language=language,
    )
    return VoiceTranscribeResponse(**result)


from pydantic import BaseModel, Field


class VoiceDiagnosticIn(BaseModel):
    elder_id: int = Field(..., ge=1)
    language: str = Field(default="en", max_length=16)
    reminder_id: Optional[str] = Field(default=None, max_length=64)
    schedule_id: Optional[int] = Field(default=None, ge=1)
    reminder_triggered: bool = False
    reminder_triggered_at: Optional[str] = Field(default=None, max_length=64)
    popup_displayed: bool = False
    notification_permission: str = Field(default="default", max_length=32)
    notification_attempted: bool = False
    tts_provider: Optional[str] = Field(default=None, max_length=64)
    tts_playback_started: bool = False
    tts_error: Optional[str] = Field(default=None, max_length=128)
    recording_started: bool = False
    recording_started_at: Optional[str] = Field(default=None, max_length=64)
    recording_ended_at: Optional[str] = Field(default=None, max_length=64)
    recording_duration_ms: Optional[int] = Field(default=None, ge=0)
    asr_provider: Optional[str] = Field(default=None, max_length=64)
    detected_language: Optional[str] = Field(default=None, max_length=16)
    transcription_duration_ms: Optional[int] = Field(default=None, ge=0)
    transcript: Optional[str] = Field(default=None, max_length=500)
    intent: Optional[str] = Field(default=None, max_length=64)
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    conversation_state: Optional[str] = Field(default=None, max_length=64)
    action_executed: bool = False
    backend_action_result: Optional[str] = Field(default=None, max_length=256)
    dashboard_synced: bool = False
    response_language: Optional[str] = Field(default=None, max_length=16)
    failure_stage: Optional[str] = Field(default=None, max_length=64)
    details: Optional[str] = Field(default=None, max_length=500)


@router.post("/diagnostics")
def post_voice_diagnostic(
    payload: VoiceDiagnosticIn,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Record a structured voice/reminder diagnostic event (no raw audio or tokens)."""
    elder = resolve_query_elder_access(
        elder_id=payload.elder_id, user=user, db=db, settings=settings, device=device
    )
    return record_voice_diagnostic(
        VoiceDiagnosticEvent(
            elder_id=elder.id,
            language=payload.language,
            reminder_id=payload.reminder_id,
            schedule_id=payload.schedule_id,
            reminder_triggered=payload.reminder_triggered,
            reminder_triggered_at=payload.reminder_triggered_at,
            popup_displayed=payload.popup_displayed,
            notification_permission=payload.notification_permission,
            notification_attempted=payload.notification_attempted,
            tts_provider=payload.tts_provider,
            tts_playback_started=payload.tts_playback_started,
            tts_error=payload.tts_error,
            recording_started=payload.recording_started,
            recording_started_at=payload.recording_started_at,
            recording_ended_at=payload.recording_ended_at,
            recording_duration_ms=payload.recording_duration_ms,
            asr_provider=payload.asr_provider,
            detected_language=payload.detected_language,
            transcription_duration_ms=payload.transcription_duration_ms,
            transcript=payload.transcript,
            intent=payload.intent,
            confidence=payload.confidence,
            conversation_state=payload.conversation_state,
            action_executed=payload.action_executed,
            backend_action_result=payload.backend_action_result,
            dashboard_synced=payload.dashboard_synced,
            response_language=payload.response_language,
            failure_stage=payload.failure_stage,
            details=payload.details,
        )
    )


@router.get("/diagnostics")
def get_voice_diagnostics(
    elder_id: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Return recent structured diagnostic events for the authorized elder."""
    elder = resolve_query_elder_access(
        elder_id=elder_id, user=user, db=db, settings=settings, device=device
    )
    return {"items": list_voice_diagnostics(elder_id=elder.id, limit=limit)}


@router.post("/synthesize")
def voice_synthesize(
    payload: VoiceSynthesizeRequest,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Synthesize spoken WAV audio in the requested language using local offline TTS."""
    resolve_query_elder_access(
        elder_id=payload.elder_id, user=user, db=db, settings=settings, device=device
    )
    result = synthesize_local(text=payload.text, language=payload.language)
    return Response(
        content=result["audio_bytes"],
        media_type=result.get("media_type", "audio/wav"),
        headers={
            "X-Voice-Provider": result["provider"],
            "X-Voice-Language": result["language"],
            "X-Voice-Latency-Ms": str(result["processing_time_ms"]),
            "X-Voice-Sample-Rate": str(result["sampling_rate"]),
        },
    )
