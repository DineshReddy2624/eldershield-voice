"""Local LLM Intelligence Engine using Ollama with strict structured output and safety guardrails.

Only proposes whitelisted intents from structured JSON; FastAPI validates and executes
all actual operations. Never executes SQL, Python, shell commands, or arbitrary code.
Gracefully falls back to deterministic rules if Ollama is unavailable or times out.
"""

import json
import os
import time
from typing import Any, Dict, Optional
import urllib.request

ALLOWED_INTENTS = frozenset(
    {
        "TAKEN",
        "LATER",
        "MEDICINE_STATUS",
        "SAFE",
        "HELP",
        "SOS",
        "CONTACT_INFO",
        "CANCEL",
        "CONFIRM_YES",
        "CONFIRM_NO",
        "UNKNOWN",
    }
)

DEFAULT_OLLAMA_URL = os.getenv("ELDERSHIELD_OLLAMA_URL", "http://127.0.0.1:11434")
DEFAULT_LLM_MODEL = os.getenv("ELDERSHIELD_LLM_MODEL", "qwen2.5:3b")
LLM_TIMEOUT_SEC = float(os.getenv("ELDERSHIELD_LLM_TIMEOUT_SEC", "4.0"))

_SYSTEM_PROMPT = (
    "You are ElderShield's local intent classifier for elderly care. "
    "Classify the elder's utterance into strict JSON with keys: "
    '{"intent": "<ONE_OF_ALLOWED>", "confidence": <0.0_to_1.0>}. '
    "Allowed intents: TAKEN, LATER, MEDICINE_STATUS, SAFE, HELP, SOS, "
    "CONTACT_INFO, CANCEL, CONFIRM_YES, CONFIRM_NO, UNKNOWN. "
    "Never invent actions or guess missing words; if unclear, return UNKNOWN."
)


def is_ollama_available() -> bool:
    """Return True if local Ollama daemon responds within 0.5s."""
    try:
        with urllib.request.urlopen(f"{DEFAULT_OLLAMA_URL}/api/tags", timeout=0.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def propose_intent_with_local_llm(
    *,
    transcript: str,
    language: str,
    conversation_state: str,
    pending_medicine_name: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Ask local Ollama LLM for a structured intent proposal; returns None on error/timeout."""
    cleaned = transcript.strip()
    if not cleaned:
        return None

    context_line = f"Conversation state: {conversation_state}."
    if pending_medicine_name:
        context_line += f" Active medicine question: {pending_medicine_name}."

    prompt = (
        f"{_SYSTEM_PROMPT}\n"
        f"{context_line}\n"
        f"Language: {language}\n"
        f'Utterance: "{cleaned}"\n'
        "JSON:"
    )
    payload = {
        "model": DEFAULT_LLM_MODEL,
        "prompt": prompt,
        "format": "json",
        "stream": False,
        "options": {"temperature": 0, "num_predict": 48},
    }
    req = urllib.request.Request(
        f"{DEFAULT_OLLAMA_URL}/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=LLM_TIMEOUT_SEC) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        parsed = json.loads(raw.get("response", "{}"))
        intent = str(parsed.get("intent", "UNKNOWN")).strip().upper()
        if intent not in ALLOWED_INTENTS:
            intent = "UNKNOWN"
        confidence = float(parsed.get("confidence", 0.0))
        confidence = max(0.0, min(1.0, confidence))
        return {
            "intent": intent,
            "confidence": confidence,
            "model": DEFAULT_LLM_MODEL,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
        }
    except Exception:
        return None
