"""Phase 7 Step 1 unit tests: RAM-aware local LLM selection, timeouts, fallback, and bounded memory."""

from datetime import timedelta
import io
import json
from unittest.mock import patch

from app.core.time import utcnow
from app.services.voice import conversation_manager as cm
from app.services.voice import intelligence as intel


def _fake_urlopen_response(payload: dict, status: int = 200):
    raw = json.dumps(payload).encode("utf-8")

    class _Resp(io.BytesIO):
        def __init__(self, data: bytes, code: int) -> None:
            super().__init__(data)
            self.status = code

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    return _Resp(raw, status)


def test_model_selection_primary_and_ram_fallback() -> None:
    installed = ["qwen2.5:3b", "gemma3:1b", "llama3:latest"]
    assert intel.select_local_llm_model(installed_models=installed, loaded_models=[], available_ram_gb=4.0) == "qwen2.5:3b"
    assert intel.select_local_llm_model(installed_models=installed, loaded_models=[], available_ram_gb=1.8) == "gemma3:1b"
    assert intel.select_local_llm_model(installed_models=installed, loaded_models=["qwen2.5:3b"], available_ram_gb=1.2) == "qwen2.5:3b"
    assert intel.select_local_llm_model(installed_models=[], loaded_models=[], available_ram_gb=8.0) is None


def test_cold_and_warm_timeouts_and_keep_alive() -> None:
    intel.clear_warm_model_cache()
    assert intel.get_inference_timeout_sec("qwen2.5:3b", loaded_models=[]) == intel.LLM_COLD_TIMEOUT_SEC
    assert intel.LLM_COLD_TIMEOUT_SEC >= 15.0
    assert intel.LLM_WARM_TIMEOUT_SEC >= 8.0

    # When loaded in /api/ps or marked warm, warm timeout is used
    assert intel.get_inference_timeout_sec("qwen2.5:3b", loaded_models=["qwen2.5:3b"]) == intel.LLM_WARM_TIMEOUT_SEC
    intel.mark_model_warm("gemma3:1b")
    assert intel.get_inference_timeout_sec("gemma3:1b", loaded_models=[]) == intel.LLM_WARM_TIMEOUT_SEC
    intel.clear_warm_model_cache()


def test_structured_9_category_json_and_reply_proposal() -> None:
    intel.clear_warm_model_cache()
    captured_payloads = []

    def fake_urlopen(req, timeout=None):
        url = req if isinstance(req, str) else req.full_url
        if url.endswith("/api/tags"):
            return _fake_urlopen_response({"models": [{"name": "qwen2.5:3b"}, {"name": "gemma3:1b"}]})
        if url.endswith("/api/ps"):
            return _fake_urlopen_response({"models": []})
        if url.endswith("/api/generate"):
            captured_payloads.append((json.loads(req.data.decode("utf-8")), timeout))
            return _fake_urlopen_response(
                {
                    "response": json.dumps(
                        {
                            "category": "MEDICINE_CONVERSATION",
                            "intent": "MEDICINE_STATUS",
                            "confidence": 0.91,
                            "needs_clarification": False,
                            "reply_proposal": "మీ తర్వాతి మందు రాత్రి 8:30 గంటలకు ఉంది.",
                        }
                    )
                }
            )
        raise AssertionError(f"Unexpected URL: {url}")

    with (
        patch("app.services.voice.intelligence.get_available_ram_gb", return_value=3.8),
        patch("urllib.request.urlopen", side_effect=fake_urlopen),
    ):
        res = intel.propose_intent_with_local_llm(
            transcript="తర్వాత ఏ మందు ఉంది?",
            language="te",
            conversation_state="IDLE",
            conversation_history=[{"role": "elder", "text": "నమస్కారం", "language": "te"}],
            current_topic="medicine",
        )

    assert res is not None
    assert res["category"] == "MEDICINE_CONVERSATION"
    assert res["intent"] == "MEDICINE_STATUS"
    assert res["confidence"] == 0.91
    assert res["needs_clarification"] is False
    assert "8:30" in res["reply_proposal"]
    assert res["model"] == "qwen2.5:3b"
    assert res["cold_start"] is True
    assert res["timeout_used_sec"] == intel.LLM_COLD_TIMEOUT_SEC
    assert captured_payloads[0][0]["keep_alive"] == intel.LLM_KEEP_ALIVE
    assert captured_payloads[0][1] == intel.LLM_COLD_TIMEOUT_SEC


def test_ollama_unavailable_returns_none_gracefully() -> None:
    intel.clear_warm_model_cache()
    with patch("urllib.request.urlopen", side_effect=OSError("Connection refused")):
        assert intel.is_ollama_available() is False
        assert (
            intel.propose_intent_with_local_llm(
                transcript="When is my next tablet?",
                language="en",
                conversation_state="IDLE",
            )
            is None
        )


def test_conversation_history_bounds_followups_expiry_and_isolation() -> None:
    cm.clear_all_voice_sessions()
    s1 = cm.get_voice_session("elder", 101)
    s2 = cm.get_voice_session("elder", 202)

    # 1. Bounded history (MAX_CONVERSATION_TURNS = 8)
    for i in range(12):
        cm.append_conversation_turn(s1, role="elder", text=f"Turn {i}", language="en")
    assert len(s1.turns) == cm.MAX_CONVERSATION_TURNS
    assert s1.turns[0].text == "Turn 4"
    assert s1.turns[-1].text == "Turn 11"

    # 2. Cross-Elder isolation
    assert len(s2.turns) == 0
    cm.set_active_medicine_context(
        s1,
        log_id=55,
        medicine_name="BP Tablet",
        dosage="5mg",
        scheduled_time_label="8:30 PM",
        status="PENDING",
    )
    assert s2.active_medicine_context is None
    assert cm.resolve_followup_reference(s2, "When should I take it?") is None

    # 3. Follow-up reference resolution for Elder 101
    ref1 = cm.resolve_followup_reference(s1, "What is that tablet for?")
    ref2 = cm.resolve_followup_reference(s1, "When should I take it?")
    ref_te = cm.resolve_followup_reference(s1, "ఆ మందు ఎప్పుడు వేసుకోవాలి?")
    assert ref1 is not None and ref1["medicine_name"] == "BP Tablet"
    assert ref2 is not None and ref2["scheduled_time_label"] == "8:30 PM"
    assert ref_te is not None and ref_te["medicine_name"] == "BP Tablet"

    # 4. Completed medicine context clears without deleting general conversation history
    s1.active_medicine_context.status = "TAKEN"
    s1.state = "AWAITING_CONFIRMATION"
    s1.active_question = "TAKEN_CONFIRM"
    cleared = cm.clear_expired_or_completed_medicine_context(s1)
    assert cleared is True
    assert s1.active_medicine_context is None
    assert s1.state == "IDLE"
    assert len(s1.turns) == cm.MAX_CONVERSATION_TURNS  # general history preserved!

    # 5. Expired medicine context clears both active context and expired reference
    cm.set_active_medicine_context(
        s1,
        log_id=56,
        medicine_name="Sugar Tablet",
        scheduled_time_label="9:00 PM",
        status="PENDING",
        ttl=timedelta(seconds=10),
    )
    future = utcnow() + timedelta(seconds=60)
    assert cm.clear_expired_or_completed_medicine_context(s1, now=future) is True
    assert s1.active_medicine_context is None
    assert s1.last_referenced_medicine_name is None
    assert len(s1.turns) == cm.MAX_CONVERSATION_TURNS
