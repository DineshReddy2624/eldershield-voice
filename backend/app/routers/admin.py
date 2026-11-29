"""Admin-only monitoring, user/elder/device management, and audit log endpoints."""

from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.deps import get_current_admin
from app.core.exceptions import AppError
from app.core.time import utcnow
from app.database.session import get_db, verify_database_mode
from app.models import (
    AuditLog,
    ElderDevice,
    ElderProfile,
    IncidentStatus,
    PairingSession,
    SosIncident,
    User,
)
from app.schemas.admin import (
    AdminDashboardResponse,
    AdminDeviceItem,
    AdminIncidentItem,
    AdminUserStatusUpdate,
    AuditLogItem,
)
from app.schemas.auth import UserResponse
from app.schemas.elders import ElderResponse
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/api/admin", tags=["Admin"])


@router.get("/dashboard", response_model=AdminDashboardResponse)
def admin_dashboard(
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdminDashboardResponse:
    """Return system-wide metrics and health status for the Admin overview."""
    _ = admin
    db_mode, db_ok = verify_database_mode(db)
    total_users = db.query(User).count()
    total_adults = db.query(User).filter(User.role == "family").count()
    total_elders = db.query(ElderProfile).count()
    total_active_devices = (
        db.query(ElderDevice)
        .filter(ElderDevice.is_active.is_(True), ElderDevice.revoked_at.is_(None))
        .count()
    )
    active_incidents = (
        db.query(SosIncident)
        .filter(
            SosIncident.status.in_(
                [IncidentStatus.PENDING_CANCEL, IncidentStatus.OPEN]
            )
        )
        .count()
    )
    pending_pairings = (
        db.query(PairingSession)
        .filter(PairingSession.status == "PENDING_ADULT_APPROVAL")
        .count()
    )
    return AdminDashboardResponse(
        total_users=total_users,
        total_adults=total_adults,
        total_elders=total_elders,
        total_active_devices=total_active_devices,
        active_incidents=active_incidents,
        pending_pairings=pending_pairings,
        database_mode=db_mode,
        database_connected=db_ok,
        app_env=settings.app_env,
        smtp_configured=settings.smtp_configured,
    )


@router.get("/users", response_model=List[UserResponse])
def admin_list_users(
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> List[UserResponse]:
    """List all registered users for Admin management."""
    _ = admin
    users = db.query(User).order_by(User.id.desc()).all()
    return [UserResponse.model_validate(u) for u in users]


@router.patch("/users/{user_id}", response_model=UserResponse)
def admin_update_user_status(
    user_id: int,
    payload: AdminUserStatusUpdate,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Activate or suspend a user account."""
    target = db.query(User).filter(User.id == user_id).first()
    if target is None:
        raise AppError(404, "USER_NOT_FOUND", "User not found.")
    if target.id == admin.id and not payload.is_active:
        raise AppError(400, "CANNOT_DISABLE_SELF", "Cannot deactivate your own admin account.")

    target.is_active = payload.is_active
    record_audit_log(
        db,
        actor_type="admin",
        actor_id=str(admin.id),
        action="ADMIN_USER_STATUS_UPDATED",
        target_type="user",
        target_id=str(target.id),
        details={"is_active": payload.is_active},
    )
    db.commit()
    db.refresh(target)
    return UserResponse.model_validate(target)


@router.get("/elders", response_model=List[ElderResponse])
def admin_list_elders(
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> List[ElderResponse]:
    """List all elder profiles in the system."""
    _ = admin
    elders = db.query(ElderProfile).order_by(ElderProfile.id.desc()).all()
    return [ElderResponse.model_validate(e) for e in elders]


@router.get("/devices", response_model=List[AdminDeviceItem])
def admin_list_devices(
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> List[AdminDeviceItem]:
    """List all paired elder devices across the system."""
    _ = admin
    rows = (
        db.query(ElderDevice, ElderProfile)
        .join(ElderProfile, ElderProfile.id == ElderDevice.elder_id)
        .order_by(ElderDevice.paired_at.desc())
        .all()
    )
    return [
        AdminDeviceItem(
            id=d.id,
            elder_id=d.elder_id,
            elder_name=e.display_name,
            device_identifier=d.device_identifier,
            device_name=d.device_name,
            is_active=d.is_active,
            paired_at=d.paired_at,
            last_seen_at=d.last_seen_at,
            revoked_at=d.revoked_at,
        )
        for d, e in rows
    ]


@router.delete("/devices/{device_id}")
def admin_revoke_device(
    device_id: int,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Revoke any elder device session as an Administrator."""
    device = db.query(ElderDevice).filter(ElderDevice.id == device_id).first()
    if device is None:
        raise AppError(404, "DEVICE_NOT_FOUND", "Elder device not found.")
    device.is_active = False
    device.revoked_at = utcnow()
    record_audit_log(
        db,
        actor_type="admin",
        actor_id=str(admin.id),
        action="ADMIN_DEVICE_REVOKED",
        target_type="elder_device",
        target_id=str(device.id),
    )
    db.commit()
    return {"ok": True, "device_id": device.id, "revoked": True}


@router.get("/incidents", response_model=List[AdminIncidentItem])
def admin_list_incidents(
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
    limit: int = Query(default=100, ge=1, le=500),
) -> List[AdminIncidentItem]:
    """List recent SOS incidents across all elders."""
    _ = admin
    rows = (
        db.query(SosIncident, ElderProfile)
        .join(ElderProfile, ElderProfile.id == SosIncident.elder_id)
        .order_by(SosIncident.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        AdminIncidentItem(
            id=inc.id,
            elder_id=inc.elder_id,
            elder_name=e.display_name,
            status=inc.status.value if hasattr(inc.status, "value") else str(inc.status),
            source=inc.source,
            acknowledged_by=inc.acknowledged_by,
            created_at=inc.created_at,
            closed_at=inc.closed_at,
        )
        for inc, e in rows
    ]


@router.get("/audit-logs", response_model=List[AuditLogItem])
def admin_list_audit_logs(
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
    limit: int = Query(default=100, ge=1, le=500),
) -> List[AuditLogItem]:
    """Return security and administrative audit logs."""
    _ = admin
    logs = (
        db.query(AuditLog)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
        .all()
    )
    return [AuditLogItem.model_validate(entry) for entry in logs]
