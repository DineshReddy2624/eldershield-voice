"""Notification abstraction and Demo Mode simulated notification adapter."""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.time import ensure_utc, utcnow
from app.models import FamilyContact, IncidentEvent, NotificationLog, SosIncident
from app.services import events


class NotificationAdapter(ABC):
    """Abstract interface for SOS alert delivery adapters."""

    @abstractmethod
    def send_sos_alert(
        self,
        db: Session,
        contact: FamilyContact,
        incident: SosIncident,
        ack_link: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> NotificationLog:
        """Dispatch an SOS alert for the given contact and incident."""


class DemoNotificationAdapter(NotificationAdapter):
    """Demo Mode adapter recording simulated alerts without sending SMS or real notifications."""

    def send_sos_alert(
        self,
        db: Session,
        contact: FamilyContact,
        incident: SosIncident,
        ack_link: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> NotificationLog:
        return self.send_demo(
            db=db,
            contact=contact,
            incident=incident,
            ack_link=ack_link,
            now=now,
        )

    def send_demo(
        self,
        db: Session,
        contact: FamilyContact,
        incident: SosIncident,
        ack_link: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> NotificationLog:
        """Persist simulated incident event and notification log rows and publish live event."""
        event_time = ensure_utc(now) if now is not None else utcnow()

        event_row = IncidentEvent(
            incident_id=incident.id,
            event=f"CONTACT_{contact.priority}_ALERTED (simulated)",
            contact_id=contact.id,
            level=contact.priority,
            channel="DEMO_SIMULATED",
            delivery_status="SIMULATED_SENT",
            event_time=event_time,
        )
        log_row = NotificationLog(
            incident_id=incident.id,
            contact_id=contact.id,
            channel="DEMO_SIMULATED",
            status="SIMULATED_SENT",
            provider_reference=f"demo-inc-{incident.id}-lvl-{contact.priority}",
            created_at=event_time,
        )
        db.add(event_row)
        db.add(log_row)
        db.flush()

        payload = {
            "incident_id": incident.id,
            "event": event_row.event,
            "contact_id": contact.id,
            "contact_name": contact.name,
            "level": contact.priority,
            "channel": "DEMO_SIMULATED",
            "delivery_status": "SIMULATED_SENT",
            "status": "SIMULATED_SENT",
        }
        if ack_link is not None:
            payload["ack_link"] = ack_link
        events.publish(incident.elder_id, "incident_event", payload)
        return log_row

    def send_family_alert(
        self,
        db: Session,
        elder_id: int,
        event_type: str,
        message: str,
        provider_reference: str,
        extra_payload: Optional[Dict[str, Any]] = None,
        now: Optional[datetime] = None,
    ) -> NotificationLog:
        """Record a simulated family alert for medicine/check-in events (DEMO_SIMULATED)."""
        event_time = ensure_utc(now) if now is not None else utcnow()
        primary_contact = (
            db.query(FamilyContact)
            .filter(
                FamilyContact.elder_id == elder_id,
                FamilyContact.enabled.is_(True),
            )
            .order_by(FamilyContact.priority.asc())
            .first()
        )
        log_row = NotificationLog(
            incident_id=None,
            contact_id=primary_contact.id if primary_contact is not None else None,
            channel="DEMO_SIMULATED",
            status="SIMULATED_SENT",
            provider_reference=provider_reference,
            created_at=event_time,
        )
        db.add(log_row)
        db.flush()

        payload: Dict[str, Any] = {
            "channel": "DEMO_SIMULATED",
            "status": "SIMULATED_SENT",
            "message": message,
            "contact_id": primary_contact.id if primary_contact is not None else None,
        }
        if extra_payload:
            payload.update(extra_payload)
        events.publish(elder_id, event_type, payload)
        return log_row
