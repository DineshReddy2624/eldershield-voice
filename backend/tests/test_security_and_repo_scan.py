"""Security, privacy, and repository-wide forbidden-phrase / secret-pattern scan tests."""

import asyncio
from datetime import timedelta
from pathlib import Path
import re
from typing import Any, Dict, List

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.time import utcnow
from app.models import ElderProfile
from app.services import escalation, events

REPO_ROOT = Path(__file__).resolve().parents[2]

SCAN_TARGETS = [
    REPO_ROOT / "backend" / "app",
    REPO_ROOT / "frontend" / "src",
    REPO_ROOT / "database",
    REPO_ROOT / "docker-compose.yml",
    REPO_ROOT / ".env.example",
]

TEXT_EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx", ".sql", ".yml", ".yaml", ".json", ".example"}

FORBIDDEN_PHRASE_PATTERNS = [
    re.compile(r"\b" + "emergency" + r"\s+" + "detected" + r"\b", re.IGNORECASE),
    re.compile(
        r"\b" + "emergency" + r"\s+" + "services" + r"\s+(?:were\s+)?(?:contacted|called)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bcalled\s+" + "emergency" + r"\s+" + "services" + r"\b", re.IGNORECASE),
    re.compile(r"\b112\s+(?:was\s+)?(?:contacted|called)\b", re.IGNORECASE),
]

SECRET_PATTERNS = [
    ("OpenAI-style key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b")),
    ("Google/Gemini key", re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b")),
    ("Twilio Account SID", re.compile(r"\bAC[0-9a-fA-F]{32}\b")),
    ("Hardcoded JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub Token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    (
        "Non-placeholder Postgres URI",
        re.compile(r"postgres(?:ql)?://[^<\s:]+:[^<\s@]+@"),
    ),
]


def _iter_repo_source_files() -> List[Path]:
    files: List[Path] = []
    for target in SCAN_TARGETS:
        if not target.exists():
            continue
        if target.is_file():
            files.append(target)
        else:
            for item in target.rglob("*"):
                if (
                    item.is_file()
                    and "__pycache__" not in item.parts
                    and "node_modules" not in item.parts
                    and (item.suffix in TEXT_EXTENSIONS or item.name == ".env.example")
                ):
                    files.append(item)
    return files


def test_repo_wide_has_no_forbidden_phrases_or_hardcoded_api_keys() -> None:
    """Grep source tree for forbidden emergency claims and hardcoded API-key/secret patterns."""
    source_files = _iter_repo_source_files()
    assert len(source_files) >= 10

    for file_path in source_files:
        text = file_path.read_text(encoding="utf-8", errors="ignore")
        for pattern in FORBIDDEN_PHRASE_PATTERNS:
            match = pattern.search(text)
            assert match is None, f"Forbidden phrase {match.group(0)!r} found in {file_path}"

        for label, secret_re in SECRET_PATTERNS:
            match = secret_re.search(text)
            assert match is None, f"Potential {label} found in {file_path}"


def test_responses_and_sse_never_leak_phones_tokens_or_secrets(
    client_no_scheduler: TestClient,
    db_session: Session,
    seeded_elder: ElderProfile,
    seeded_contacts,
    auth_session: Dict[str, Any],
    clock,
) -> None:
    """SOS responses, incident history, ack summary, config status, auth, and SSE omit phones/secrets."""
    raw_phone_1 = seeded_contacts[0].phone
    jwt_secret = get_settings().jwt_secret_key

    # Verify /api/config/status
    status_text = client_no_scheduler.get("/api/config/status").text
    assert raw_phone_1 not in status_text
    assert jwt_secret not in status_text

    # Verify auth user response excludes hashed_password
    assert "hashed_password" not in str(auth_session["user"])

    # Trigger and escalate SOS while capturing published SSE envelope
    captured_links: List[str] = []
    sse_payloads: List[Dict[str, Any]] = []

    async def _exercise_sse_and_sos() -> None:
        events.set_event_loop(asyncio.get_running_loop())
        q = events.subscribe(seeded_elder.id)
        try:
            t0 = clock.set(utcnow())
            inc = escalation.trigger_sos(
                db=db_session,
                elder=seeded_elder,
                source="button",
                settings=Settings(_env_file=None),
                now=t0,
            )

            # Capture simulated notification link without weakening SSE queue sanitization
            orig_publish = events.publish

            def _spy_publish(elder_id: int, event_type: str, payload=None) -> None:
                if payload and "ack_link" in payload:
                    captured_links.append(payload["ack_link"])
                orig_publish(elder_id, event_type, payload)

            events.publish = _spy_publish
            try:
                escalation.tick(
                    db=db_session,
                    now=t0 + timedelta(seconds=5),
                    settings=Settings(_env_file=None),
                )
            finally:
                events.publish = orig_publish

            await asyncio.sleep(0.02)
            while not q.empty():
                sse_payloads.append(q.get_nowait())

            assert len(captured_links) == 1
            raw_token = captured_links[0].split("/ack/")[-1]

            # Active SOS & incident history never expose phones, tokens, or secrets
            active_text = client_no_scheduler.get("/api/sos/active").text
            history_text = client_no_scheduler.get(
                f"/api/elders/{seeded_elder.id}/incidents"
            ).text
            for body_text in (active_text, history_text):
                assert raw_phone_1 not in body_text
                assert raw_token not in body_text
                assert jwt_secret not in body_text

            # SSE payloads never expose phones or raw tokens
            sse_blob = str(sse_payloads)
            assert raw_phone_1 not in sse_blob
            assert raw_token not in sse_blob
            assert "ack_link" not in sse_blob

            # Ack response excludes phone, full name, timezone, pairing code
            ack_resp = client_no_scheduler.get(f"/api/ack/{raw_token}")
            assert ack_resp.status_code == 200
            ack_json = ack_resp.json()
            assert set(ack_json.keys()) == {
                "incident_id",
                "status",
                "elder_first_name",
                "level",
                "created_at",
            }
            assert ack_json["elder_first_name"] == "Lakshmi"
            assert seeded_elder.display_name not in ack_resp.text
            assert raw_phone_1 not in ack_resp.text
            assert "pairing_code" not in ack_resp.text
        finally:
            events.unsubscribe(seeded_elder.id, q)
            events.clear_event_loop()

    asyncio.run(_exercise_sse_and_reset_safe(_exercise_sse_and_sos))


async def _exercise_sse_and_reset_safe(coro_fn):
    await coro_fn()
