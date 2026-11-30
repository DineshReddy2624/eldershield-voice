"""Tests for Step 8 SSE event bus, streaming endpoint, voice stub, context gating, and privacy."""

import asyncio
import json
import logging
import socket
import threading
from typing import List

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy.orm import Session
import uvicorn

from app.config import Settings, get_settings
from app.main import create_application
from app.models import SosIncident
from app.routers import stream as stream_router
from app.services import events, intent as intent_service


def test_events_queue_layer_bounded_overflow_sanitization_and_worker_thread() -> None:
    """Queue drops oldest on overflow, strips phones/tokens, and accepts publishes from worker threads."""

    async def _run() -> None:
        events.set_event_loop(asyncio.get_running_loop())
        q = events.subscribe(elder_id=1, maxsize=2)
        try:
            assert events.subscriber_count(1) == 1

            def _worker_publish(seq: int) -> None:
                events.publish(
                    1,
                    "sos_update",
                    {
                        "seq": seq,
                        "phone": "+91 00000 00001",
                        "ack_link": "/ack/raw-secret-token",
                        "token": "secret",
                    },
                )

            for idx in (1, 2, 3):
                t = threading.Thread(target=_worker_publish, args=(idx,))
                t.start()
                t.join()

            await asyncio.sleep(0.05)

            received = [q.get_nowait(), q.get_nowait()]
            assert q.empty()
            assert [r["payload"]["seq"] for r in received] == [2, 3]
            for item in received:
                assert item["type"] == "sos_update"
                assert item["ts"].endswith("Z") or item["ts"].endswith("+00:00")
                assert "phone" not in item["payload"]
                assert "ack_link" not in item["payload"]
                assert "token" not in item["payload"]
        finally:
            events.unsubscribe(1, q)
            assert events.subscriber_count(1) == 0
            events.clear_event_loop()

    asyncio.run(_run())


def test_sse_streaming_endpoint_receives_state_change_heartbeat_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /api/stream/{elder_id} streams SSE events, headers, heartbeat, and unsubscribes on disconnect."""
    monkeypatch.setenv("SCHEDULER_ENABLED", "false")
    get_settings.cache_clear()
    monkeypatch.setattr(stream_router, "HEARTBEAT_INTERVAL_SEC", 0.05)

    async def _run_stream_test() -> None:
        app = create_application()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        sock.listen(16)
        port = sock.getsockname()[1]

        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            log_level="warning",
            access_log=False,
        )
        server = uvicorn.Server(config)
        server_task = asyncio.create_task(server.serve(sockets=[sock]))

        try:
            while not server.started:
                await asyncio.sleep(0.02)

            base_url = f"http://127.0.0.1:{port}"
            async with httpx.AsyncClient(base_url=base_url, timeout=5.0) as ac:
                async with ac.stream("GET", "/api/stream/1") as resp:
                    assert resp.status_code == 200
                    assert "text/event-stream" in resp.headers["content-type"]
                    assert resp.headers["cache-control"] == "no-cache"
                    assert resp.headers["x-accel-buffering"] == "no"
                    assert resp.headers["connection"] == "keep-alive"

                    lines_iter = resp.aiter_lines()
                    first_line = await asyncio.wait_for(anext(lines_iter), timeout=2.0)
                    assert first_line == ": connected"
                    assert events.subscriber_count(1) == 1

                    trig_resp = await ac.post(
                        "/api/sos/trigger", json={"elder_id": 1, "source": "button"}
                    )
                    assert trig_resp.status_code == 201

                    seen_sos_update = False
                    seen_heartbeat = False
                    deadline = asyncio.get_running_loop().time() + 3.0
                    while asyncio.get_running_loop().time() < deadline and not (
                        seen_sos_update and seen_heartbeat
                    ):
                        line = await asyncio.wait_for(anext(lines_iter), timeout=1.0)
                        if line == ": heartbeat":
                            seen_heartbeat = True
                        if line.startswith("data: "):
                            envelope = json.loads(line[len("data: ") :])
                            if envelope["type"] == "sos_update":
                                assert envelope["payload"]["status"] == "PENDING_CANCEL"
                                assert envelope["ts"].endswith("Z")
                                seen_sos_update = True

                    assert seen_sos_update is True
                    assert seen_heartbeat is True

                # Allow uvicorn disconnect handler to unwind try/finally
                for _ in range(20):
                    if events.subscriber_count(1) == 0:
                        break
                    await asyncio.sleep(0.02)
                assert events.subscriber_count(1) == 0

                # Outside demo mode with no token -> 401
                prod_settings = Settings(_env_file=None, app_env="production")
                app.dependency_overrides[get_settings] = lambda: prod_settings
                unauth_stream = await ac.get("/api/stream/1")
                assert unauth_stream.status_code == 401
        finally:
            app.dependency_overrides.clear()
            server.should_exit = True
            await asyncio.wait_for(server_task, timeout=5.0)
            sock.close()
            get_settings.cache_clear()

    asyncio.run(asyncio.wait_for(_run_stream_test(), timeout=10.0))


def test_voice_stub_and_context_gating_and_confidence_threshold(
    client_no_scheduler: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unrecognized phrases return UNKNOWN; known phrases match; context gating & threshold are enforced."""
    unknown_resp = client_no_scheduler.post(
        "/api/voice/interpret",
        json={
            "transcript": "random unrecognized words",
            "locale": "te-IN",
            "context": "NONE",
            "confidence": 0.95,
        },
    )
    assert unknown_resp.status_code == 200
    assert unknown_resp.json()["intent"] == "UNKNOWN"
    assert unknown_resp.json()["spoken_reply_key"] == "voice.unknown"
    assert db_session.query(SosIncident).count() == 0

    help_resp = client_no_scheduler.post(
        "/api/voice/interpret",
        json={
            "transcript": "help me please",
            "locale": "te-IN",
            "context": "NONE",
            "confidence": 0.95,
        },
    )
    assert help_resp.status_code == 200
    assert help_resp.json()["intent"] == "SOS"
    assert help_resp.json()["spoken_reply_key"] == "voice.sos"

    contexts = ["NONE", "MEDICINE_PROMPT", "CHECKIN_PROMPT", "SOS_CANCEL_WINDOW"]
    expected_allowed = {
        "SOS": set(contexts),
        "HELP": set(contexts),
        "TAKEN": {"MEDICINE_PROMPT"},
        "LATER": {"MEDICINE_PROMPT"},
        "SAFE": {"CHECKIN_PROMPT"},
        "CANCEL": {"SOS_CANCEL_WINDOW"},
    }

    for candidate_intent, allowed_contexts in expected_allowed.items():
        monkeypatch.setattr(
            intent_service,
            "interpret",
            lambda _t, _l, _c, conf, _intent=candidate_intent: intent_service.IntentResult(
                intent=_intent,
                confidence=conf,
                spoken_reply_key=f"voice.{_intent.lower()}",
            ),
        )
        for ctx in contexts:
            res = client_no_scheduler.post(
                "/api/voice/interpret",
                json={
                    "transcript": "sample phrase",
                    "locale": "hi-IN",
                    "context": ctx,
                    "confidence": 0.9,
                },
            )
            assert res.status_code == 200
            data = res.json()
            if ctx in allowed_contexts:
                assert data["intent"] == candidate_intent
                assert data["spoken_reply_key"] == f"voice.{candidate_intent.lower()}"
            else:
                assert data["intent"] == "UNKNOWN"
                assert data["spoken_reply_key"] == "voice.unknown"

            low_res = client_no_scheduler.post(
                "/api/voice/interpret",
                json={
                    "transcript": "sample phrase",
                    "locale": "ta-IN",
                    "context": ctx,
                    "confidence": 0.5,
                },
            )
            assert low_res.status_code == 200
            assert low_res.json()["intent"] == "UNKNOWN"
            assert low_res.json()["spoken_reply_key"] == "voice.unknown"

    assert db_session.query(SosIncident).count() == 0


def test_voice_interpret_never_logs_transcript_text(
    client_no_scheduler: TestClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Log capture confirms transcript text never appears in application logs."""
    secret_transcript = "PRIVATE_ELDER_SPEECH_TRANSCRIPT_998877"
    with caplog.at_level(logging.DEBUG):
        resp = client_no_scheduler.post(
            "/api/voice/interpret",
            json={
                "transcript": secret_transcript,
                "locale": "en-IN",
                "context": "MEDICINE_PROMPT",
                "confidence": 0.85,
            },
        )
    assert resp.status_code == 200

    voice_logs = [
        r.getMessage() for r in caplog.records if r.name == "eldershield.voice"
    ]
    assert len(voice_logs) == 1
    assert "intent=UNKNOWN" in voice_logs[0]
    assert "locale=en-IN" in voice_logs[0]
    assert "confidence=0.85" in voice_logs[0]
    assert all(secret_transcript not in r.getMessage() for r in caplog.records)
