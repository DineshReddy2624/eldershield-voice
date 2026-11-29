"""In-memory multi-turn conversation state manager for the voice assistant."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import threading
from typing import Dict, List, Optional, Tuple

from app.core.time import utcnow

SESSION_TTL = timedelta(minutes=5)


@dataclass
class VoiceSessionState:
    """Tracks multi-step conversation state for a single elder/caller session."""

    elder_id: int
    state: str = "IDLE"  # IDLE | AWAITING_CONFIRMATION | DISAMBIGUATE_MEDICINE | SOS_ACTIVE
    pending_action: Optional[str] = None
    pending_medicine_log_id: Optional[int] = None
    pending_medicine_name: Optional[str] = None
    candidate_medicines: List[Dict[str, object]] = field(default_factory=list)
    active_incident_id: Optional[int] = None
    last_intent: str = "NONE"
    last_reply_text: str = ""
    speech_rate: str = "normal"  # normal | slow
    updated_at: datetime = field(default_factory=utcnow)


_lock = threading.Lock()
_sessions: Dict[Tuple[str, int], VoiceSessionState] = {}


def _session_key(actor_scope: str, elder_id: int) -> Tuple[str, int]:
    return (actor_scope, elder_id)


def get_voice_session(actor_scope: str, elder_id: int) -> VoiceSessionState:
    """Return active conversation state or create a fresh one if expired/missing."""
    now = utcnow()
    key = _session_key(actor_scope, elder_id)
    with _lock:
        existing = _sessions.get(key)
        if existing is None or (now - existing.updated_at) > SESSION_TTL:
            fresh = VoiceSessionState(elder_id=elder_id, updated_at=now)
            _sessions[key] = fresh
            return fresh
        return existing


def reset_voice_session(actor_scope: str, elder_id: int) -> VoiceSessionState:
    """Reset conversation state back to IDLE."""
    key = _session_key(actor_scope, elder_id)
    with _lock:
        fresh = VoiceSessionState(elder_id=elder_id, updated_at=utcnow())
        _sessions[key] = fresh
        return fresh


def clear_all_voice_sessions() -> None:
    """Clear all voice sessions (used in tests and demo reset)."""
    with _lock:
        _sessions.clear()
