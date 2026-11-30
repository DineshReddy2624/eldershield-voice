"""Local Multilingual Conversational Intelligence Engine using Ollama.

Provides RAM-aware local model selection (qwen2.5:3b primary, gemma3:1b fallback),
separate cold-start and warm-inference timeouts, keep_alive lifecycle management,
9-category routing classification, and natural multilingual response proposals.

Safety guardrails:
- Only proposes structured JSON classifications and natural reply drafts.
- Never executes SQL, Python, shell commands, or direct medicine status changes.
- Gracefully returns None / deterministic fallback when Ollama is unavailable.
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any, Dict, List, Optional
import urllib.request

try:
    import psutil
except ImportError:
    psutil = None  # type: ignore[assignment]

CONVERSATION_CATEGORIES = frozenset(
    {
        "APPLICATION_ACTION",
        "MEDICINE_CONVERSATION",
        "CHECKIN_CONVERSATION",
        "SOS_OR_HELP",
        "GENERAL_CONVERSATION",
        "ELDER_PROFILE_INFORMATION",
        "FAMILY_CONTACT_INFORMATION",
        "CLARIFICATION_REQUIRED",
        "UNKNOWN",
    }
)

ALLOWED_INTENTS = frozenset(
    {
        "TAKEN",
        "LATER",
        "MEDICINE_STATUS",
        "NEXT_MEDICINE",
        "MEDICINE_INFO",
        "SAFE",
        "HELP",
        "SOS",
        "CONTACT_INFO",
        "ELDER_PROFILE_INFO",
        "GENERAL_QUESTION",
        "CANCEL",
        "CONFIRM_YES",
        "CONFIRM_NO",
        "UNKNOWN",
    }
)

ALLOWED_PROPOSED_ACTIONS = frozenset(
    {
        "GET_TODAY_MEDICINES",
        "GET_NEXT_MEDICINE",
        "GET_MEDICINE_STATUS",
        "GET_ELDER_PROFILE",
        "GET_FAMILY_CONTACTS",
        "GET_CHECKIN_STATUS",
        "REQUEST_FAMILY_HELP",
        "MARK_CHECKIN_SAFE",
        "REPEAT_LAST_RESPONSE",
        "CHANGE_LANGUAGE",
        "NAVIGATE_HOME",
        "NAVIGATE_BACK",
    }
)

ALLOWED_REQUESTED_DATA = frozenset(
    {
        "today_medicines",
        "next_medicine",
        "elder_profile",
        "family_contacts",
        "checkin_status",
    }
)

SUPPORTED_LLM_LANGUAGES = frozenset({"en", "te", "hi", "ta"})

DEFAULT_OLLAMA_URL = os.getenv("ELDERSHIELD_OLLAMA_URL", "http://127.0.0.1:11434")
PRIMARY_LLM_MODEL = os.getenv("ELDERSHIELD_LLM_MODEL", "qwen2.5:3b")
FALLBACK_LLM_MODEL = os.getenv("ELDERSHIELD_LLM_FALLBACK_MODEL", "gemma3:1b")
# Backward-compatible alias
DEFAULT_LLM_MODEL = PRIMARY_LLM_MODEL

LLM_MIN_PRIMARY_RAM_GB = float(os.getenv("ELDERSHIELD_LLM_MIN_PRIMARY_RAM_GB", "2.5"))
LLM_COLD_TIMEOUT_SEC = float(os.getenv("ELDERSHIELD_LLM_COLD_TIMEOUT_SEC", "18.0"))
LLM_WARM_TIMEOUT_SEC = float(os.getenv("ELDERSHIELD_LLM_WARM_TIMEOUT_SEC", "15.0"))
LLM_TIMEOUT_SEC = float(os.getenv("ELDERSHIELD_LLM_TIMEOUT_SEC", str(LLM_COLD_TIMEOUT_SEC)))
LLM_KEEP_ALIVE = os.getenv("ELDERSHIELD_LLM_KEEP_ALIVE", "5m")

_warm_lock = threading.Lock()
_warm_models: Dict[str, float] = {}

_LANGUAGE_NAMES = {
    "en": "English",
    "te": "Telugu",
    "hi": "Hindi",
    "ta": "Tamil",
}

_SYSTEM_PROMPT = (
    "You are ElderShield's warm, respectful local voice companion for elderly care. "
    "Understand natural speech in Telugu, Hindi, Tamil, and English, including follow-ups and ASR typos. "
    "Return ONLY strict JSON:\n"
    '{"category":"<CATEGORY>","intent":"<INTENT>","language":"<en|te|hi|ta>",'
    '"confidence":0.9,"reply_proposal":"<warm_complete_sentence_in_target_language>",'
    '"requires_clarification":false,"clarification_question":null,'
    '"requested_data":[],"proposed_action":null}\n'
    "Allowed categories: APPLICATION_ACTION, MEDICINE_CONVERSATION, CHECKIN_CONVERSATION, "
    "SOS_OR_HELP, GENERAL_CONVERSATION, ELDER_PROFILE_INFORMATION, "
    "FAMILY_CONTACT_INFORMATION, CLARIFICATION_REQUIRED, UNKNOWN.\n"
    "Allowed proposed_action: GET_TODAY_MEDICINES, GET_NEXT_MEDICINE, GET_MEDICINE_STATUS, "
    "GET_ELDER_PROFILE, GET_FAMILY_CONTACTS, GET_CHECKIN_STATUS, REQUEST_FAMILY_HELP, "
    "MARK_CHECKIN_SAFE, REPEAT_LAST_RESPONSE, CHANGE_LANGUAGE, NAVIGATE_HOME, NAVIGATE_BACK, or null.\n"
    "Rules:\n"
    "- Never invent medicine names, times, dosages, phone numbers, or diagnoses.\n"
    "- Never propose marking medicine TAKEN directly; use GET_* actions for queries.\n"
    "- Always write reply_proposal as a complete, polite sentence in the target language."
)


def get_available_ram_gb() -> float:
    """Return currently available system RAM in GiB."""
    if psutil is None:
        return 2.0
    vm = psutil.virtual_memory()
    return round(vm.available / (1024 ** 3), 3)


def list_installed_ollama_models(timeout: float = 0.8) -> List[str]:
    """Return installed Ollama model names from /api/tags, or [] if unreachable."""
    try:
        with urllib.request.urlopen(f"{DEFAULT_OLLAMA_URL}/api/tags", timeout=timeout) as resp:
            if resp.status != 200:
                return []
            data = json.loads(resp.read().decode("utf-8"))
        models = data.get("models") or []
        return [str(m.get("name", "")).strip() for m in models if m.get("name")]
    except Exception:
        return []


def get_loaded_ollama_models(timeout: float = 0.8) -> List[str]:
    """Return currently loaded (warm) Ollama model names from /api/ps."""
    try:
        with urllib.request.urlopen(f"{DEFAULT_OLLAMA_URL}/api/ps", timeout=timeout) as resp:
            if resp.status != 200:
                return []
            data = json.loads(resp.read().decode("utf-8"))
        models = data.get("models") or []
        return [str(m.get("name", "")).strip() for m in models if m.get("name")]
    except Exception:
        return []


def is_ollama_available() -> bool:
    """Return True if local Ollama daemon responds within 0.5s."""
    try:
        with urllib.request.urlopen(f"{DEFAULT_OLLAMA_URL}/api/tags", timeout=0.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def _match_installed(candidate: str, installed_models: List[str]) -> Optional[str]:
    """Match exact or tag-prefixed model name in installed_models."""
    if not candidate:
        return None
    for name in installed_models:
        if name == candidate or name.split(":")[0] == candidate:
            return name
    return None


def select_local_llm_model(
    *,
    installed_models: Optional[List[str]] = None,
    loaded_models: Optional[List[str]] = None,
    available_ram_gb: Optional[float] = None,
) -> Optional[str]:
    """Select qwen2.5:3b when already loaded or RAM >= threshold, else gemma3:1b."""
    installed = installed_models if installed_models is not None else list_installed_ollama_models()
    if not installed:
        return None

    primary = _match_installed(PRIMARY_LLM_MODEL, installed)
    fallback = _match_installed(FALLBACK_LLM_MODEL, installed)
    loaded = loaded_models if loaded_models is not None else get_loaded_ollama_models()

    # If primary is already warm in Ollama RAM, reuse it instead of cold-loading fallback
    if primary and _match_installed(primary, loaded) is not None:
        return primary

    avail_gb = available_ram_gb if available_ram_gb is not None else get_available_ram_gb()
    if primary and avail_gb >= LLM_MIN_PRIMARY_RAM_GB:
        return primary
    if fallback:
        return fallback
    if primary:
        return primary
    return None


def get_inference_timeout_sec(
    model_name: str,
    *,
    loaded_models: Optional[List[str]] = None,
) -> float:
    """Return warm timeout if model is already loaded, else cold-start timeout."""
    loaded = loaded_models if loaded_models is not None else get_loaded_ollama_models()
    if _match_installed(model_name, loaded) is not None:
        return LLM_WARM_TIMEOUT_SEC
    with _warm_lock:
        last_seen = _warm_models.get(model_name)
        if last_seen is not None and (time.monotonic() - last_seen) < 240.0:
            return LLM_WARM_TIMEOUT_SEC
    return LLM_COLD_TIMEOUT_SEC


def mark_model_warm(model_name: str) -> None:
    """Record a successful inference timestamp for warm-timeout tracking."""
    with _warm_lock:
        _warm_models[model_name] = time.monotonic()


def clear_warm_model_cache() -> None:
    """Clear local warm-model tracking (used in tests and on unload)."""
    with _warm_lock:
        _warm_models.clear()


def unload_local_llm(model_name: Optional[str] = None) -> bool:
    """Ask Ollama to unload a loaded model immediately (keep_alive=0) to free RAM."""
    targets = [model_name] if model_name else (get_loaded_ollama_models() or [PRIMARY_LLM_MODEL, FALLBACK_LLM_MODEL])
    unloaded_any = False
    for target in targets:
        if not target:
            continue
        payload = {"model": target, "keep_alive": 0}
        req = urllib.request.Request(
            f"{DEFAULT_OLLAMA_URL}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                if resp.status == 200:
                    unloaded_any = True
        except Exception:
            pass
    clear_warm_model_cache()
    return unloaded_any


def get_llm_status() -> Dict[str, Any]:
    """Return current Ollama availability, RAM telemetry, and active model selection."""
    installed = list_installed_ollama_models()
    loaded = get_loaded_ollama_models() if installed else []
    avail_ram = get_available_ram_gb()
    selected = select_local_llm_model(
        installed_models=installed,
        loaded_models=loaded,
        available_ram_gb=avail_ram,
    )
    return {
        "ollama_available": bool(installed),
        "selected_model": selected,
        "installed_models": installed,
        "loaded_models": loaded,
        "available_ram_gb": avail_ram,
        "min_primary_ram_gb": LLM_MIN_PRIMARY_RAM_GB,
        "cold_timeout_sec": LLM_COLD_TIMEOUT_SEC,
        "warm_timeout_sec": LLM_WARM_TIMEOUT_SEC,
        "keep_alive": LLM_KEEP_ALIVE,
    }


def _infer_category_from_intent(intent: str) -> str:
    if intent in ("SOS", "HELP"):
        return "SOS_OR_HELP"
    if intent in ("TAKEN", "LATER", "MEDICINE_STATUS", "CONFIRM_YES", "CONFIRM_NO"):
        return "MEDICINE_CONVERSATION"
    if intent == "SAFE":
        return "CHECKIN_CONVERSATION"
    if intent == "CONTACT_INFO":
        return "FAMILY_CONTACT_INFORMATION"
    if intent == "CANCEL":
        return "APPLICATION_ACTION"
    return "UNKNOWN"


def _build_prompt(
    *,
    transcript: str,
    language: str,
    conversation_state: str,
    pending_medicine_name: Optional[str],
    conversation_history: Optional[List[Dict[str, str]]],
    current_topic: Optional[str],
    active_medicine_context: Optional[Dict[str, Any]],
    grounding_summary: Optional[str] = None,
) -> str:
    lang_label = _LANGUAGE_NAMES.get(language, language)
    lines = [
        _SYSTEM_PROMPT,
        f"Target language: {lang_label} ({language})",
        f"Conversation state: {conversation_state}",
    ]
    if current_topic:
        lines.append(f"Current topic: {current_topic}")
    if grounding_summary:
        lines.append(f"Verified DB context: {grounding_summary[:300]}")
    if active_medicine_context:
        med_name = active_medicine_context.get("medicine_name")
        med_status = active_medicine_context.get("status")
        med_time = active_medicine_context.get("scheduled_time_label")
        lines.append(
            f"Active medicine context: name={med_name}, status={med_status}, time={med_time}"
        )
    elif pending_medicine_name:
        lines.append(f"Active medicine question: {pending_medicine_name}")

    if conversation_history:
        lines.append("Recent conversation:")
        for turn in conversation_history[-6:]:
            role = "Elder" if turn.get("role") == "elder" else "Assistant"
            text = str(turn.get("text", "")).strip()
            if text:
                lines.append(f"  {role}: {text[:160]}")

    lines.append(f'Utterance: "{transcript}"')
    lines.append("JSON:")
    return "\n".join(lines)


def propose_intent_with_local_llm(
    *,
    transcript: str,
    language: str,
    conversation_state: str,
    pending_medicine_name: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, str]]] = None,
    current_topic: Optional[str] = None,
    active_medicine_context: Optional[Dict[str, Any]] = None,
    grounding_summary: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Ask local Ollama LLM for structured category, intent, tool proposal, and natural reply.

    Returns None on empty input, Ollama unavailability, invalid JSON, or timeout.
    """
    cleaned = transcript.strip()
    if not cleaned:
        return None

    installed = list_installed_ollama_models()
    loaded = get_loaded_ollama_models() if installed else []
    model_name = select_local_llm_model(installed_models=installed, loaded_models=loaded)
    if not model_name:
        return None

    cold_start = _match_installed(model_name, loaded) is None
    timeout_sec = get_inference_timeout_sec(model_name, loaded_models=loaded)

    prompt = _build_prompt(
        transcript=cleaned,
        language=language,
        conversation_state=conversation_state,
        pending_medicine_name=pending_medicine_name,
        conversation_history=conversation_history,
        current_topic=current_topic,
        active_medicine_context=active_medicine_context,
        grounding_summary=grounding_summary,
    )
    payload = {
        "model": model_name,
        "prompt": prompt,
        "format": "json",
        "stream": False,
        "keep_alive": LLM_KEEP_ALIVE,
        "options": {"temperature": 0, "num_predict": 110},
    }
    req = urllib.request.Request(
        f"{DEFAULT_OLLAMA_URL}/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        parsed = json.loads(raw.get("response", "{}"))
        if not isinstance(parsed, dict):
            return None

        intent = str(parsed.get("intent", "UNKNOWN")).strip().upper()
        if intent not in ALLOWED_INTENTS:
            intent = "UNKNOWN"

        raw_category = str(parsed.get("category", "")).strip().upper()
        category = (
            raw_category
            if raw_category in CONVERSATION_CATEGORIES
            else _infer_category_from_intent(intent)
        )

        raw_lang = str(parsed.get("language", language)).strip().lower().split("-")[0]
        resolved_lang = raw_lang if raw_lang in SUPPORTED_LLM_LANGUAGES else language

        confidence = float(parsed.get("confidence", 0.0))
        confidence = max(0.0, min(1.0, confidence))
        needs_clarification = bool(
            parsed.get(
                "requires_clarification",
                parsed.get("needs_clarification", category == "CLARIFICATION_REQUIRED"),
            )
        )
        clarification_question = parsed.get("clarification_question")
        clarification_str = (
            str(clarification_question).strip()[:300]
            if clarification_question is not None and str(clarification_question).strip()
            else None
        )
        reply_proposal = str(parsed.get("reply_proposal", "")).strip()[:400]

        raw_requested = parsed.get("requested_data") or []
        requested_data = [
            str(item).strip()
            for item in (raw_requested if isinstance(raw_requested, list) else [])
            if str(item).strip() in ALLOWED_REQUESTED_DATA
        ]

        raw_action = parsed.get("proposed_action")
        proposed_action = (
            str(raw_action).strip().upper()
            if raw_action is not None and str(raw_action).strip().upper() in ALLOWED_PROPOSED_ACTIONS
            else None
        )

        mark_model_warm(model_name)
        return {
            "category": category,
            "intent": intent,
            "language": resolved_lang,
            "confidence": confidence,
            "requires_clarification": needs_clarification,
            "needs_clarification": needs_clarification,
            "clarification_question": clarification_str,
            "reply_proposal": reply_proposal,
            "requested_data": requested_data,
            "proposed_action": proposed_action,
            "model": model_name,
            "cold_start": cold_start,
            "timeout_used_sec": timeout_sec,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
        }
    except Exception:
        return None
