"""SQLAlchemy database configuration with automatic SQLite fallback."""

import logging
from pathlib import Path
from typing import Generator, Tuple

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import Settings, get_settings

logger = logging.getLogger("eldershield.database")


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def _build_sqlite_engine(sqlite_path: str) -> Engine:
    """Create a SQLite SQLAlchemy engine and ensure its parent directory exists."""
    db_file = Path(sqlite_path)
    if db_file.parent and str(db_file.parent) != ".":
        db_file.parent.mkdir(parents=True, exist_ok=True)
    sqlite_url = f"sqlite:///{db_file.as_posix()}"
    return create_engine(
        sqlite_url,
        connect_args={"check_same_thread": False},
        future=True,
    )


def create_database_engine(settings: Settings) -> Tuple[Engine, str]:
    """
    Create the database engine based on settings.

    Uses SQLite by default. If DATABASE_URL is configured and DATABASE_MODE allows
    PostgreSQL, attempts to connect to PostgreSQL/Supabase and falls back to
    SQLite with a warning if the connection fails.
    """
    mode = settings.database_mode.strip().lower()
    db_url = settings.database_url.strip()

    if mode != "sqlite" and db_url:
        try:
            pg_engine = create_engine(
                db_url,
                pool_pre_ping=True,
                connect_args={"connect_timeout": 5},
                future=True,
            )
            with pg_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("Connected to PostgreSQL database successfully.")
            return pg_engine, "postgresql"
        except Exception as exc:
            logger.warning(
                "Optional PostgreSQL connection unavailable (%s). Falling back to SQLite.",
                type(exc).__name__,
            )

    sqlite_engine = _build_sqlite_engine(settings.sqlite_path)
    logger.info("Using SQLite database at %s.", settings.sqlite_path)
    return sqlite_engine, "sqlite"


_settings = get_settings()
engine, ACTIVE_DATABASE_MODE = create_database_engine(_settings)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Initialize database tables and seed minimal demo records if empty."""
    from app.models.demo import DemoProfile  # noqa: F401

    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        existing_count = db.query(DemoProfile).count()
        if existing_count == 0:
            demo_records = [
                DemoProfile(
                    name="Lakshmi Devi",
                    role="elder",
                    preferred_language="te",
                    status_note="Morning check-in pending (Demo)",
                ),
                DemoProfile(
                    name="Ramesh Kumar",
                    role="elder",
                    preferred_language="hi",
                    status_note="All systems normal (Demo)",
                ),
                DemoProfile(
                    name="Meenakshi Sundaram",
                    role="elder",
                    preferred_language="ta",
                    status_note="Evening reminder scheduled (Demo)",
                ),
                DemoProfile(
                    name="Ananya Reddy",
                    role="family",
                    preferred_language="en",
                    status_note="Primary caregiver (Demo)",
                ),
            ]
            db.add_all(demo_records)
            db.commit()
            logger.info("Seeded %d demo profiles into %s database.", len(demo_records), ACTIVE_DATABASE_MODE)
