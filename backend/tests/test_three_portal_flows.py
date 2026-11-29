"""End-to-end tests for OTP limits, Adult/Elder profiles, QR pairing, device revocation, and Admin RBAC."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.core.time import utcnow
from app.models import EmailVerificationToken, PairingSession, User


def _register_and_verify_adult(client: TestClient, email: str, name: str = "Adult User") -> str:
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": "StrongPassword123!",
            "confirm_password": "StrongPassword123!",
            "preferred_language": "en",
        },
    )
    assert reg.status_code == 201
    otp = reg.json()["demo_otp"]
    ver = client.post("/api/auth/verify-otp", json={"email": email, "otp": otp})
    assert ver.status_code == 200
    return ver.json()["access_token"]


def test_otp_attempt_limit_expiry_reuse_and_cooldown(client: TestClient, db_session: Session) -> None:
    """Test wrong OTP attempts, cooldown, expiry, and single-use consumption."""
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "OTP Tester",
            "email": "otp@example.com",
            "password": "StrongPassword123!",
            "confirm_password": "StrongPassword123!",
            "preferred_language": "en",
        },
    )
    assert reg.status_code == 201
    otp = reg.json()["demo_otp"]

    # Resend immediately hits cooldown
    cooldown = client.post("/api/auth/resend-otp", json={"email": "otp@example.com"})
    assert cooldown.status_code == 429
    assert cooldown.json()["code"] == "OTP_COOLDOWN"

    # 5 wrong attempts hit max attempts
    for _ in range(5):
        wrong = client.post("/api/auth/verify-otp", json={"email": "otp@example.com", "otp": "000000"})
        assert wrong.status_code == 400

    blocked = client.post("/api/auth/verify-otp", json={"email": "otp@example.com", "otp": otp})
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "OTP_MAX_ATTEMPTS"

    # Backdate token created_at to bypass cooldown and test expiry
    latest = (
        db_session.query(EmailVerificationToken)
        .filter(EmailVerificationToken.email == "otp@example.com")
        .order_by(EmailVerificationToken.id.desc())
        .first()
    )
    assert latest is not None
    latest.created_at = utcnow() - timedelta(minutes=5)
    db_session.commit()

    resent = client.post("/api/auth/resend-otp", json={"email": "otp@example.com"})
    assert resent.status_code == 200
    new_otp = resent.json()["demo_otp"]
    assert new_otp != otp

    # Expire the new OTP and verify 410
    latest2 = (
        db_session.query(EmailVerificationToken)
        .filter(EmailVerificationToken.email == "otp@example.com", EmailVerificationToken.consumed_at.is_(None))
        .order_by(EmailVerificationToken.id.desc())
        .first()
    )
    assert latest2 is not None
    latest2.expires_at = utcnow() - timedelta(minutes=1)
    latest2.created_at = utcnow() - timedelta(minutes=5)
    db_session.commit()

    expired = client.post("/api/auth/verify-otp", json={"email": "otp@example.com", "otp": new_otp})
    assert expired.status_code == 410
    assert expired.json()["code"] == "OTP_EXPIRED"

    # Resend and verify cleanly, then test single-use
    resent2 = client.post("/api/auth/resend-otp", json={"email": "otp@example.com"})
    assert resent2.status_code == 200
    final_otp = resent2.json()["demo_otp"]

    ok = client.post("/api/auth/verify-otp", json={"email": "otp@example.com", "otp": final_otp})
    assert ok.status_code == 200

    reused = client.post("/api/auth/verify-otp", json={"email": "otp@example.com", "otp": final_otp})
    assert reused.status_code == 400


def test_adult_profile_multi_elder_and_cross_adult_isolation(client: TestClient) -> None:
    """Adults can complete profile, manage multiple elders, and cannot access another Adult's elders."""
    token_a = _register_and_verify_adult(client, "adulta@example.com", "Adult A")
    token_b = _register_and_verify_adult(client, "adultb@example.com", "Adult B")

    # Complete Adult A profile
    prof = client.put(
        "/api/adult/profile",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "full_name": "Adult A Updated",
            "phone_number": "+919876543210",
            "preferred_language": "te",
            "relationship_to_elder": "Daughter",
            "address": "Hyderabad",
            "emergency_contact_name": "Ravi",
            "emergency_contact_phone": "+919876543211",
        },
    )
    assert prof.status_code == 200
    assert prof.json()["profile_completed"] is True

    # Create 2 elders for Adult A
    e1 = client.post(
        "/api/elders",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"display_name": "Elder One", "language": "te", "age": 74},
    )
    e2 = client.post(
        "/api/elders",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"display_name": "Elder Two", "language": "hi", "age": 78},
    )
    assert e1.status_code == 201 and e2.status_code == 201
    e1_id = e1.json()["id"]

    # Edit Elder One
    upd = client.put(
        f"/api/elders/{e1_id}",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"age": 75, "medical_notes": "Diabetes"},
    )
    assert upd.status_code == 200
    assert upd.json()["age"] == 75

    # Adult B cannot access Elder One
    forbidden = client.get(
        f"/api/elders/{e1_id}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert forbidden.status_code == 403


def test_qr_pairing_approval_rejection_and_device_revocation(
    client: TestClient, db_session: Session
) -> None:
    """Full QR/manual pairing lifecycle: submit -> pending -> approve -> restricted session -> revoke."""
    token_a = _register_and_verify_adult(client, "parenta@example.com", "Parent A")
    token_b = _register_and_verify_adult(client, "parentb@example.com", "Parent B")

    elder_resp = client.post(
        "/api/elders",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"display_name": "Grandma Sita", "language": "hi"},
    )
    elder_id = elder_resp.json()["id"]

    # 1. Create pairing session
    created = client.post(
        "/api/pairing/create",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"elder_id": elder_id},
    )
    assert created.status_code == 200
    cdata = created.json()
    assert cdata["status"] == "WAITING_FOR_ELDER"
    assert cdata["qr_svg_data_uri"].startswith("data:image/svg+xml")
    code = cdata["pairing_code"]
    pairing_id = cdata["pairing_id"]

    # 2. Elder submits code -> PENDING_ADULT_APPROVAL
    sub = client.post(
        "/api/pairing/submit",
        json={"pairing_code": code, "device_name": "Samsung A15"},
    )
    assert sub.status_code == 200
    assert sub.json()["status"] == "PENDING_ADULT_APPROVAL"
    claim_token = sub.json()["claim_token"]

    # Reusing the same code fails
    reuse = client.post(
        "/api/pairing/submit",
        json={"pairing_code": code, "device_name": "Attacker Phone"},
    )
    assert reuse.status_code == 409

    # Before approval, claim returns PENDING_ADULT_APPROVAL without session
    pre_claim = client.post(
        f"/api/pairing/{pairing_id}/claim",
        json={"claim_token": claim_token},
    )
    assert pre_claim.status_code == 200
    assert pre_claim.json()["status"] == "PENDING_ADULT_APPROVAL"
    assert pre_claim.json()["session"] is None

    # Wrong adult cannot approve
    wrong_approve = client.post(
        f"/api/pairing/{pairing_id}/approve",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert wrong_approve.status_code == 403

    # Adult A sees pending and approves
    pending = client.get("/api/pairing/pending", headers={"Authorization": f"Bearer {token_a}"})
    assert pending.status_code == 200
    assert len(pending.json()) == 1

    approved = client.post(
        f"/api/pairing/{pairing_id}/approve",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"
    device_id = approved.json()["device"]["id"]

    # Double approval rejected
    double_app = client.post(
        f"/api/pairing/{pairing_id}/approve",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert double_app.status_code == 409

    # 3. Elder claims restricted device session
    claimed = client.post(
        f"/api/pairing/{pairing_id}/claim",
        json={"claim_token": claim_token},
    )
    assert claimed.status_code == 200
    sess = claimed.json()["session"]
    assert sess is not None
    dev_token = sess["access_token"]

    # Device can access /api/elder-device/me and its own elder's check-in, NOT Adult/Admin routes
    me = client.get("/api/elder-device/me", headers={"Authorization": f"Bearer {dev_token}"})
    assert me.status_code == 200
    assert me.json()["elder"]["id"] == elder_id

    blocked_adult = client.get("/api/adult/profile", headers={"Authorization": f"Bearer {dev_token}"})
    assert blocked_adult.status_code == 403

    # 4. Adult revokes device -> immediate 401 DEVICE_REVOKED
    rev = client.delete(
        f"/api/elders/{elder_id}/devices/{device_id}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert rev.status_code == 200

    after_rev = client.get("/api/elder-device/me", headers={"Authorization": f"Bearer {dev_token}"})
    assert after_rev.status_code == 401
    assert after_rev.json()["code"] == "DEVICE_REVOKED"

    # 5. Rejection flow
    created2 = client.post(
        "/api/pairing/create",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"elder_id": elder_id},
    )
    raw_token2 = created2.json()["pairing_url"].split("token=")[-1]
    sub2 = client.post("/api/pairing/submit", json={"pairing_token": raw_token2})
    pid2 = sub2.json()["pairing_id"]
    claim2 = sub2.json()["claim_token"]

    rej = client.post(f"/api/pairing/{pid2}/reject", headers={"Authorization": f"Bearer {token_a}"})
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"

    c2 = client.post(f"/api/pairing/{pid2}/claim", json={"claim_token": claim2})
    assert c2.status_code == 200
    assert c2.json()["status"] == "REJECTED"
    assert c2.json()["session"] is None

    # 6. Expired pairing code
    created3 = client.post(
        "/api/pairing/create",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"elder_id": elder_id},
    )
    ps3 = db_session.get(PairingSession, created3.json()["pairing_id"])
    assert ps3 is not None
    ps3.expires_at = utcnow() - timedelta(minutes=1)
    db_session.commit()

    exp_sub = client.post(
        "/api/pairing/submit",
        json={"pairing_code": created3.json()["pairing_code"]},
    )
    assert exp_sub.status_code == 410


def test_admin_rbac_and_audit_logs(client: TestClient, db_session: Session) -> None:
    """Non-admins are blocked from /api/admin/*; provisioned Admin can access dashboard and audit logs."""
    adult_token = _register_and_verify_adult(client, "normal@example.com", "Normal Adult")
    blocked = client.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {adult_token}"})
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "FORBIDDEN_ADMIN"

    admin_user = User(
        full_name="Root Admin",
        email="admin@eldershield.local",
        hashed_password=hash_password("AdminSecretPass123!"),
        role="admin",
        preferred_language="en",
        is_email_verified=True,
        is_active=True,
        profile_completed=True,
    )
    db_session.add(admin_user)
    db_session.commit()

    login = client.post(
        "/api/auth/login",
        json={"email": "admin@eldershield.local", "password": "AdminSecretPass123!"},
    )
    assert login.status_code == 200
    admin_token = login.json()["access_token"]

    dash = client.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {admin_token}"})
    assert dash.status_code == 200
    assert dash.json()["total_users"] >= 2

    logs = client.get("/api/admin/audit-logs", headers={"Authorization": f"Bearer {admin_token}"})
    assert logs.status_code == 200
    assert len(logs.json()) >= 1
