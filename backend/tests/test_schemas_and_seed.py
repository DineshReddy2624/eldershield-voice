"""Tests for Step 3 Pydantic v2 schemas, AppError handler, deterministic seeding, and GET /api/elders."""

from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, register_exception_handlers
from app.models import (
    CheckinStatus,
    DemoProfile,
    ElderProfile,
    FamilyContact,
    IncidentStatus,
    Medicine,
    MedicineStatus,
    Schedule,
    ScheduleKind,
)
from app.schemas import (
    AckSummaryResponse,
    CheckinStatusResponse,
    ContactUpsertRequest,
    DemoResetResponse,
    DemoSimulationResponse,
    ElderResponse,
    IncidentEventResponse,
    MedicineResponse,
    PairResponse,
    SSEEventEnvelope,
    ScheduleCreateRequest,
    SosIncidentResponse,
    VoiceInterpretRequest,
)
from app.seed import DEMO_PAIRING_CODE, seed_demo_data


def _assert_iso_utc(ts_str: str) -> None:
    assert ts_str.endswith("Z") or ts_str.endswith("+00:00"), f"Not ISO UTC: {ts_str}"
    parsed = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
    assert parsed.tzinfo is not None


def test_seed_is_idempotent_with_deterministic_fake_data(db_session: Session) -> None:
    """Calling seed_demo_data twice produces no duplicate elders, contacts, medicines, or schedules."""
    assert db_session.query(DemoProfile).count() == 4
    assert db_session.query(ElderProfile).count() == 1
    assert db_session.query(FamilyContact).count() == 3
    assert db_session.query(Medicine).count() == 2
    assert db_session.query(Schedule).count() == 2

    # Second seed call must insert nothing
    seed_demo_data(db_session)

    assert db_session.query(DemoProfile).count() == 4
    assert db_session.query(ElderProfile).count() == 1
    assert db_session.query(FamilyContact).count() == 3
    assert db_session.query(Medicine).count() == 2
    assert db_session.query(Schedule).count() == 2

    elder = db_session.query(ElderProfile).one()
    assert elder.pairing_code == DEMO_PAIRING_CODE
    contacts = (
        db_session.query(FamilyContact).order_by(FamilyContact.priority.asc()).all()
    )
    assert [c.priority for c in contacts] == [1, 2, 3]
    assert contacts[0].phone == "+91 00000 00001"

    schedules = db_session.query(Schedule).all()
    assert {s.kind for s in schedules} == {ScheduleKind.MEDICINE, ScheduleKind.CHECKIN}


def test_get_elders_returns_seeded_elder_with_utc_timestamp(client: TestClient) -> None:
    """GET /api/elders returns the seeded elder with ISO 8601 UTC timestamp."""
    resp = client.get("/api/elders")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    elder = data[0]
    assert elder["display_name"] == "Lakshmi Devi"
    assert elder["language"] == "te"
    assert elder["timezone"] == "Asia/Kolkata"
    assert elder["pairing_code"] == DEMO_PAIRING_CODE
    assert elder["pairing_used_at"] is None
    _assert_iso_utc(elder["created_at"])


def test_app_error_returns_detail_and_code_and_keeps_422_compatible() -> None:
    """AppError produces {detail, code} while 422 keeps {error, detail}."""
    test_app = FastAPI()
    register_exception_handlers(test_app)

    @test_app.get("/api/test-domain-error")
    def trigger_domain_error() -> None:
        raise AppError(status_code=404, code="ELDER_NOT_FOUND", detail="Elder not found.")

    @test_app.post("/api/test-validation")
    def trigger_validation(payload: ContactUpsertRequest) -> ContactUpsertRequest:
        return payload

    test_client = TestClient(test_app)
    err_resp = test_client.get("/api/test-domain-error")
    assert err_resp.status_code == 404
    assert err_resp.json() == {"detail": "Elder not found.", "code": "ELDER_NOT_FOUND"}

    val_resp = test_client.post(
        "/api/test-validation",
        json={"name": "Bad", "phone": "bad", "priority": 9},
    )
    assert val_resp.status_code == 422
    val_body = val_resp.json()
    assert val_body["error"] == "Validation Error"
    assert isinstance(val_body["detail"], list)


def test_ack_summary_schema_is_minimal_and_has_no_phone_field() -> None:
    """AckSummaryResponse exposes only minimal fields and never includes phone or full profile."""
    allowed_fields = {"incident_id", "status", "elder_first_name", "level", "created_at"}
    assert set(AckSummaryResponse.model_fields.keys()) == allowed_fields
    json_props = set(AckSummaryResponse.model_json_schema()["properties"].keys())
    assert json_props == allowed_fields
    assert "phone" not in json_props
    assert "phone_number" not in json_props
    assert "pairing_code" not in json_props


def test_all_domain_response_schemas_serialize_datetimes_as_iso_utc() -> None:
    """Every domain response schema converts naive datetimes and serializes ISO 8601 UTC."""
    naive = datetime(2026, 11, 29, 8, 0, 0)

    models = [
        ElderResponse(
            id=1,
            display_name="Lakshmi Devi",
            language="te",
            timezone="Asia/Kolkata",
            pairing_code="DEMO-PAIR-1001",
            pairing_used_at=naive,
            created_at=naive,
        ),
        PairResponse(
            elder_id=1,
            display_name="Lakshmi Devi",
            language="te",
            timezone="Asia/Kolkata",
            paired_at=naive,
        ),
        SosIncidentResponse(
            id=10,
            elder_id=1,
            status=IncidentStatus.OPEN,
            current_level=1,
            next_escalation_at=naive,
            created_at=naive,
            acknowledged_at=naive,
            acknowledged_by="Ananya Demo",
            response_time_sec=5.0,
            events=[
                IncidentEventResponse(
                    id=1,
                    incident_id=10,
                    event="CONTACT_1_NOTIFIED",
                    contact_id=1,
                    level=1,
                    channel="DEMO_SIMULATED",
                    delivery_status="SIMULATED",
                    event_time=naive,
                )
            ],
        ),
        AckSummaryResponse(
            incident_id=10,
            status=IncidentStatus.OPEN,
            elder_first_name="Lakshmi",
            level=1,
            created_at=naive,
        ),
        MedicineResponse(
            id=1,
            elder_id=1,
            name="Metformin",
            dosage_label="500 mg",
            active=True,
            today_status=MedicineStatus.PENDING,
            scheduled_for=naive,
            next_reminder_at=naive,
            responded_at=naive,
        ),
        CheckinStatusResponse(
            id=1,
            elder_id=1,
            scheduled_for=naive,
            status=CheckinStatus.PENDING,
            status_label="Pending",
            responded_at=naive,
            next_reminder_at=naive,
        ),
        SSEEventEnvelope(type="sos.updated", payload={"incident_id": 10}, ts=naive),
        DemoSimulationResponse(message="Demo simulated", incident_id=10, timestamp=naive),
        DemoResetResponse(message="Demo reset", elder_id=1, timestamp=naive),
    ]

    for model in models:
        dumped = model.model_dump(mode="json")
        for key in (
            "created_at",
            "pairing_used_at",
            "paired_at",
            "next_escalation_at",
            "acknowledged_at",
            "event_time",
            "scheduled_for",
            "next_reminder_at",
            "responded_at",
            "ts",
            "timestamp",
        ):
            if key in dumped and dumped[key] is not None:
                _assert_iso_utc(dumped[key])
        if "events" in dumped:
            for ev in dumped["events"]:
                _assert_iso_utc(ev["event_time"])


def test_schema_field_validation_rules() -> None:
    """Phone pattern, priority 1-3, locale allowlist, and HH:MM format are enforced."""
    valid_contact = ContactUpsertRequest(
        name="Ananya Demo",
        phone="+91 00000 00001",
        priority=1,
        preferred_language="te",
    )
    assert valid_contact.phone == "+91 00000 00001"

    with pytest.raises(ValidationError):
        ContactUpsertRequest(name="Bad Phone", phone="abc-123", priority=1)
    with pytest.raises(ValidationError):
        ContactUpsertRequest(name="Bad Priority", phone="+91 00000 00001", priority=4)

    with pytest.raises(ValidationError):
        ScheduleCreateRequest(
            kind=ScheduleKind.CHECKIN, scheduled_time="25:00", timezone="Asia/Kolkata"
        )
    with pytest.raises(ValidationError):
        ScheduleCreateRequest(
            kind=ScheduleKind.MEDICINE, medicine_id=None, scheduled_time="08:00"
        )

    valid_voice = VoiceInterpretRequest(
        transcript="help me", locale="te-IN", context="HOME", confidence=0.9
    )
    assert valid_voice.locale == "te-IN"
    with pytest.raises(ValidationError):
        VoiceInterpretRequest(transcript="help", locale="ur-IN", context="HOME")  # type: ignore[arg-type]


def test_openapi_json_is_clean(client: TestClient) -> None:
    """GET /openapi.json generates cleanly and includes /api/elders and ElderResponse."""
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    spec = resp.json()
    assert "/api/elders" in spec["paths"]
    assert "get" in spec["paths"]["/api/elders"]
    assert "ElderResponse" in spec["components"]["schemas"]
    assert spec["components"]["schemas"]["ElderResponse"]["properties"]["created_at"]["format"] == "date-time"
