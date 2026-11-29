"""Portable SQLAlchemy column type helpers for ElderShield Voice."""

from datetime import datetime
from enum import Enum
from typing import Optional, Type

from sqlalchemy import DateTime, Enum as SAEnum
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

from app.core.time import ensure_utc


class UTCDateTime(TypeDecorator[datetime]):
    """Portable DateTime column that normalizes inputs to UTC on write and attaches UTC on read."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(
        self, value: Optional[datetime], dialect: Dialect
    ) -> Optional[datetime]:
        if value is None:
            return None
        return ensure_utc(value)

    def process_result_value(
        self, value: Optional[datetime], dialect: Dialect
    ) -> Optional[datetime]:
        if value is None:
            return None
        return ensure_utc(value)


def str_enum_column(enum_cls: Type[Enum], length: int = 32) -> SAEnum:
    """Create a portable non-native VARCHAR-backed SQLAlchemy Enum column storing enum values."""
    return SAEnum(
        enum_cls,
        native_enum=False,
        create_constraint=True,
        values_callable=lambda members: [member.value for member in members],
        length=length,
    )
