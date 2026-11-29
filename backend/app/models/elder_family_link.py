"""ElderFamilyLink SQLAlchemy ORM model linking auth users to elder profiles."""

from datetime import datetime

from sqlalchemy import ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.database.session import Base
from app.models.types import UTCDateTime


class ElderFamilyLink(Base):
    """Links an authenticated family user account to an elder profile for authorization."""

    __tablename__ = "elder_family_links"
    __table_args__ = (
        UniqueConstraint("user_id", "elder_id", name="uq_elder_family_links_user_elder"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    elder_id: Mapped[int] = mapped_column(
        ForeignKey("elder_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, nullable=False
    )
