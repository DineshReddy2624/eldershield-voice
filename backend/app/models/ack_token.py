"""AckToken SQLAlchemy ORM model for hashed single-use expiring acknowledgement tokens."""

from datetime import datetime
from typing import Optional

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models.types import UTCDateTime


class AckToken(Base):
    """Stores SHA-256 hashes of single-use expiring SOS acknowledgement tokens."""

    __tablename__ = "ack_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("sos_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[int] = mapped_column(
        ForeignKey("family_contacts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
