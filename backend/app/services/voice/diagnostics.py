"""Structured in-memory diagnostic ring buffer for reminder and voice pipeline tracing."""

from collections import deque
from dataclasses import asdict, dataclass, field
import threading
from typing import Deque, Dict, List, Optional

from app.core.time import utcnow

_MAX_EVENTS = 200
_lock = threading.Lock()
_events: Deque[Dict[str, object]] = deque(maxlen=_MAX_EVENTS)


@dataclass
class VoiceDiagnosticEvent:
    """Structured trace of a single reminder or voice interaction (no raw audio or secrets)."""

    elder_id: int
    language: str
    reminder_id: Optional[str] = None
    schedule_id: Optional[int] = None
    reminder_triggered: bool = False
    reminder_triggered_at: Optional[str] = None
    popup_displayed: bool = False
    notification_permission: str = "default"
    notification_attempted: bool = False
    tts_provider: Optional[str] = None
    tts_playback_started: bool = False
    tts_error: Optional[str] = None
    recording_started: bool = False
    recording_started_at: Optional[str] = None
    recording_ended_at: Optional[str] = None
    recording_duration_ms: Optional[int] = None
    asr_provider: Optional[str] = None
    detected_language: Optional[str] = None
    transcription_duration_ms: Optional[int] = None
    transcript: Optional[str] = None
    intent: Optional[str] = None
    confidence: Optional[float] = None
    conversation_state: Optional[str] = None
    action_executed: bool = False
    backend_action_result: Optional[str] = None
    dashboard_synced: bool = False
    response_language: Optional[str] = None
    failure_stage: Optional[str] = None
    details: Optional[str] = None
    timestamp: str = field(default_factory=lambda: utcnow().isoformat())


def record_voice_diagnostic(event: VoiceDiagnosticEvent) -> Dict[str, object]:
    """Append a structured diagnostic event to the bounded ring buffer."""
    payload = asdict(event)
    with _lock:
        _events.appendleft(payload)
    return payload


def list_voice_diagnostics(elder_id: Optional[int] = None, limit: int = 50) -> List[Dict[str, object]]:
    """Return recent diagnostic events, optionally filtered by elder_id."""
    with _lock:
        items = list(_events)
    if elder_id is not None:
        items = [e for e in items if e.get("elder_id") == elder_id]
    return items[: max(1, min(limit, _MAX_EVENTS))]


def clear_voice_diagnostics() -> None:
    """Clear all buffered diagnostic events (used in tests)."""
    with _lock:
        _events.clear()
