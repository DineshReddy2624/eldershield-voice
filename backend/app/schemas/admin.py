"""Pydantic schemas for the desktop Admin Portal."""

from typing import Optional

from pydantic import BaseModel

from app.core.time import UTCBaseModel, UTCDatetime


class AdminDashboardResponse(BaseModel):
    """System-wide counts and health summary for Admin overview."""

    total_users: int
    total_adults: int
    total_elders: int
    total_active_devices: int
    active_incidents: int
    pending_pairings: int
    database_mode: str
    database_connected: bool
    app_env: str
    smtp_configured: bool


class AdminUserStatusUpdate(BaseModel):
    """Payload to activate or suspend a user account."""

    is_active: bool


class AdminDeviceItem(UTCBaseModel):
    """Device record with elder display name for Admin monitoring."""

    id: int
    elder_id: int
    elder_name: str
    device_identifier: str
    device_name: str
    is_active: bool
    paired_at: UTCDatetime
    last_seen_at: Optional[UTCDatetime] = None
    revoked_at: Optional[UTCDatetime] = None


class AdminIncidentItem(UTCBaseModel):
    """SOS incident summary for Admin monitoring."""

    id: int
    elder_id: int
    elder_name: str
    status: str
    source: str
    acknowledged_by: Optional[str] = None
    created_at: UTCDatetime
    closed_at: Optional[UTCDatetime] = None


class AuditLogItem(UTCBaseModel):
    """Audit log entry returned to Admin."""

    id: int
    actor_type: str
    actor_id: Optional[str] = None
    action: str
    target_type: Optional[str] = None
    target_id: Optional[str] = None
    details: Optional[str] = None
    ip_address: Optional[str] = None
    created_at: UTCDatetime
