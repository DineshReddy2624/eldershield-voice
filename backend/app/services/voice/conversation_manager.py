"""In-memory multi-turn conversation state & bounded memory manager for the voice assistant."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import re
import threading
from typing import Any, Dict, List, Optional, Tuple

from app.core.time import utcnow

SESSION_TTL = timedelta(minutes=5)
MEDICINE_CONTEXT_TTL = timedelta(minutes=30)
MAX_CONVERSATION_TURNS = 8

_FOLLOWUP_REFERENCE_RE = re.compile(
    r"\b(it|that|this|tablet|pill|medicine|dose|same)\b"
    r"|ఆ\s*మందు|ఈ\s*మందు|దాన్ని|అది|ఇది"
    r"|वह\s*दवा|यह\s*दवा|उसको|इसको|वो\s*गोली"
    r"|அந்த\s*மருந்து|இந்த\s*மருந்து|அதை|இதை",
    re.IGNORECASE,
)


@dataclass
class ConversationTurn:
    """Single bounded turn in an elder's voice conversation history."""

    role: str  # "elder" | "assistant"
    text: str
    language: str = "en"
    category: Optional[str] = None
    intent: Optional[str] = None
    timestamp: datetime = field(default_factory=utcnow)


@dataclass
class ActiveMedicineContext:
    """Tracks the currently discussed medicine reminder with explicit expiry."""

    log_id: Optional[int]
    medicine_name: str
    dosage: Optional[str] = None
    scheduled_time_label: Optional[str] = None
    status: str = "PENDING"  # PENDING | LATER | TAKEN | MISSED_UNCONFIRMED | CLOSED
    expires_at: datetime = field(default_factory=lambda: utcnow() + MEDICINE_CONTEXT_TTL)


@dataclass
class VoiceSessionState:
    """Tracks multi-step conversation state and bounded memory for a single elder session."""

    elder_id: int
    state: str = "IDLE"  # IDLE | AWAITING_CONFIRMATION | DISAMBIGUATE_MEDICINE | SOS_ACTIVE
    pending_action: Optional[str] = None
    active_question: Optional[str] = None  # MEDICINE_PROMPT | TAKEN_CONFIRM | LATER_CONFIRM | CHECKIN_PROMPT | SOS_CONFIRM
    pending_medicine_log_id: Optional[int] = None
    pending_medicine_name: Optional[str] = None
    candidate_medicines: List[Dict[str, object]] = field(default_factory=list)
    active_incident_id: Optional[int] = None
    last_intent: str = "NONE"
    last_reply_text: str = ""
    speech_rate: str = "normal"  # normal | slow
    updated_at: datetime = field(default_factory=utcnow)

    # Phase 7 bounded conversation memory fields
    current_language: str = "en"
    turns: List[ConversationTurn] = field(default_factory=list)
    current_topic: Optional[str] = None
    active_medicine_context: Optional[ActiveMedicineContext] = None
    last_referenced_medicine_name: Optional[str] = None
    last_referenced_medicine_time: Optional[str] = None
    last_referenced_medicine_dosage: Optional[str] = None
    pending_clarification: Optional[str] = None
    pending_confirmation: Optional[str] = None
    last_successful_action: Optional[str] = None
    last_successful_action_at: Optional[datetime] = None


_lock = threading.Lock()
_sessions: Dict[Tuple[str, int], VoiceSessionState] = {}
_replay_cache: Dict[Tuple[str, int, str], Tuple[datetime, object]] = {}


def _session_key(actor_scope: str, elder_id: int) -> Tuple[str, int]:
    return (actor_scope, elder_id)


def get_replayed_response(actor_scope: str, elder_id: int, request_id: Optional[str]) -> Optional[object]:
    """Return cached VoiceCommandResponse if request_id was already processed within TTL."""
    if not request_id:
        return None
    now = utcnow()
    key = (actor_scope, elder_id, request_id)
    with _lock:
        entry = _replay_cache.get(key)
        if entry is None:
            return None
        ts, resp = entry
        if (now - ts) > SESSION_TTL:
            _replay_cache.pop(key, None)
            return None
        return resp


def store_replayed_response(actor_scope: str, elder_id: int, request_id: Optional[str], response: object) -> None:
    """Store a processed VoiceCommandResponse for idempotent replay protection."""
    if not request_id:
        return
    now = utcnow()
    key = (actor_scope, elder_id, request_id)
    with _lock:
        if len(_replay_cache) > 500:
            cutoff = now - SESSION_TTL
            stale = [k for k, (ts, _) in _replay_cache.items() if ts < cutoff]
            for k in stale:
                _replay_cache.pop(k, None)
        _replay_cache[key] = (now, response)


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


def append_conversation_turn(
    session: VoiceSessionState,
    *,
    role: str,
    text: str,
    language: Optional[str] = None,
    category: Optional[str] = None,
    intent: Optional[str] = None,
    max_turns: int = MAX_CONVERSATION_TURNS,
) -> None:
    """Append a conversation turn while keeping history strictly bounded."""
    cleaned = text.strip()
    if not cleaned:
        return
    now = utcnow()
    lang = language or session.current_language
    session.current_language = lang
    session.updated_at = now
    session.turns.append(
        ConversationTurn(
            role=role,
            text=cleaned[:400],
            language=lang,
            category=category,
            intent=intent,
            timestamp=now,
        )
    )
    if len(session.turns) > max_turns:
        session.turns = session.turns[-max_turns:]


def set_active_medicine_context(
    session: VoiceSessionState,
    *,
    log_id: Optional[int],
    medicine_name: str,
    dosage: Optional[str] = None,
    scheduled_time_label: Optional[str] = None,
    status: str = "PENDING",
    ttl: timedelta = MEDICINE_CONTEXT_TTL,
) -> ActiveMedicineContext:
    """Bind or refresh the active medicine context for multi-turn follow-ups."""
    now = utcnow()
    ctx = ActiveMedicineContext(
        log_id=log_id,
        medicine_name=medicine_name,
        dosage=dosage,
        scheduled_time_label=scheduled_time_label,
        status=status,
        expires_at=now + ttl,
    )
    session.active_medicine_context = ctx
    session.last_referenced_medicine_name = medicine_name
    session.last_referenced_medicine_time = scheduled_time_label
    session.last_referenced_medicine_dosage = dosage
    session.current_topic = "medicine"
    session.updated_at = now
    return ctx


def clear_expired_or_completed_medicine_context(
    session: VoiceSessionState,
    *,
    now: Optional[datetime] = None,
    force_completed: bool = False,
) -> bool:
    """Clear expired/completed medicine context WITHOUT wiping general conversation history."""
    current = now or utcnow()
    ctx = session.active_medicine_context
    if ctx is None:
        return False

    is_expired = current > ctx.expires_at
    is_completed = force_completed or ctx.status.upper() in {
        "TAKEN",
        "MISSED_UNCONFIRMED",
        "CLOSED",
    }
    if not (is_expired or is_completed):
        return False

    # Preserve last_referenced_medicine_* only if it wasn't expired; if expired, clear it too
    if is_expired:
        session.last_referenced_medicine_name = None
        session.last_referenced_medicine_time = None
        session.last_referenced_medicine_dosage = None

    session.active_medicine_context = None
    session.pending_medicine_log_id = None
    session.pending_medicine_name = None
    if session.active_question in {"MEDICINE_PROMPT", "TAKEN_CONFIRM", "LATER_CONFIRM"}:
        session.active_question = None
        session.pending_action = None
        session.pending_confirmation = None
        if session.state == "AWAITING_CONFIRMATION":
            session.state = "IDLE"
    return True


def resolve_followup_reference(
    session: VoiceSessionState,
    transcript: str,
    *,
    now: Optional[datetime] = None,
) -> Optional[Dict[str, Any]]:
    """Resolve follow-up pronouns ('that tablet', 'it', 'ఆ మందు') using valid session context."""
    if not _FOLLOWUP_REFERENCE_RE.search(transcript):
        return None

    clear_expired_or_completed_medicine_context(session, now=now)
    ctx = session.active_medicine_context
    if ctx is not None:
        return {
            "medicine_name": ctx.medicine_name,
            "dosage": ctx.dosage,
            "scheduled_time_label": ctx.scheduled_time_label,
            "log_id": ctx.log_id,
            "status": ctx.status,
        }
    if session.last_referenced_medicine_name:
        return {
            "medicine_name": session.last_referenced_medicine_name,
            "dosage": session.last_referenced_medicine_dosage,
            "scheduled_time_label": session.last_referenced_medicine_time,
            "log_id": None,
            "status": None,
        }
    return None


def get_recent_turns_for_prompt(
    session: VoiceSessionState,
    limit: int = MAX_CONVERSATION_TURNS,
) -> List[Dict[str, str]]:
    """Return bounded conversation history formatted for local LLM prompting."""
    return [
        {
            "role": t.role,
            "text": t.text,
            "language": t.language,
        }
        for t in session.turns[-limit:]
    ]


def reset_voice_session(actor_scope: str, elder_id: int) -> VoiceSessionState:
    """Reset conversation state back to IDLE."""
    key = _session_key(actor_scope, elder_id)
    with _lock:
        fresh = VoiceSessionState(elder_id=elder_id, updated_at=utcnow())
        _sessions[key] = fresh
        return fresh


def clear_all_voice_sessions() -> None:
    """Clear all voice sessions and replay cache (used in tests and demo reset)."""
    with _lock:
        _sessions.clear()
        _replay_cache.clear()
