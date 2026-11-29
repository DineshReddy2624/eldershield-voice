"""Audit logging service for security-sensitive events."""

import json
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


def record_audit_log(
    db: Session,
    *,
    actor_type: str,
    action: str,
    actor_id: Optional[str] = None,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    details: Optional[Dict[str, Any] | str] = None,
    ip_address: Optional[str] = None,
) -> AuditLog:
    """Persist an immutable audit log entry without storing sensitive secrets."""
    serialized_details: Optional[str]
    if isinstance(details, dict):
        serialized_details = json.dumps(details, default=str)
    else:
        serialized_details = details

    entry = AuditLog(
        actor_type=actor_type,
        actor_id=str(actor_id) if actor_id is not None else None,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        details=serialized_details,
        ip_address=ip_address,
    )
    db.add(entry)
    return entry
