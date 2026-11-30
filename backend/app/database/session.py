"""SQLAlchemy database configuration with strict PostgreSQL mode and optional SQLite fallback."""

import logging
from pathlib import Path
from typing import Any, Dict, Generator, Tuple
from urllib.parse import parse_qs, urlparse

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import Settings, get_settings

logger = logging.getLogger("eldershield.database")


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def normalize_postgres_url(raw_url: str) -> str:
    """
    Normalize a PostgreSQL connection string for SQLAlchemy 2.0.

    Converts legacy `postgres://` scheme to `postgresql://` and validates
    that the URL uses a PostgreSQL scheme.
    """
    cleaned = raw_url.strip()
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql://" + cleaned[len("postgres://") :]
    if not (
        cleaned.startswith("postgresql://")
        or cleaned.startswith("postgresql+psycopg2://")
    ):
        raise ValueError(
            "Invalid DATABASE_URL scheme. Expected a PostgreSQL URI starting with 'postgresql://'."
        )
    return cleaned


def build_postgres_connect_args(pg_url: str) -> Dict[str, Any]:
    """
    Build psycopg2 connect_args with timeout and SSL enforcement for remote hosts.

    If `sslmode` is not already present in the query string and the target host is
    not localhost/127.0.0.1, enforces `sslmode=require` (required by Supabase).
    """
    connect_args: Dict[str, Any] = {"connect_timeout": 10}
    parsed = urlparse(pg_url)
    query_params = parse_qs(parsed.query)
    hostname = (parsed.hostname or "").lower()

    if "sslmode" not in query_params and hostname not in ("localhost", "127.0.0.1", "::1"):
        connect_args["sslmode"] = "require"

    return connect_args


def attach_sqlite_pragmas(target_engine: Engine) -> Engine:
    """Enable foreign key enforcement and WAL journal mode on SQLite connections only."""
    if target_engine.dialect.name != "sqlite":
        return target_engine

    @event.listens_for(target_engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
        finally:
            cursor.close()

    return target_engine


def _build_sqlite_engine(sqlite_path: str) -> Engine:
    """Create a SQLite SQLAlchemy engine and ensure its parent directory exists."""
    db_file = Path(sqlite_path)
    if db_file.parent and str(db_file.parent) != ".":
        db_file.parent.mkdir(parents=True, exist_ok=True)
    sqlite_url = f"sqlite:///{db_file.as_posix()}"
    sqlite_engine = create_engine(
        sqlite_url,
        connect_args={"check_same_thread": False},
        future=True,
    )
    return attach_sqlite_pragmas(sqlite_engine)


def _build_postgres_engine(pg_url: str) -> Engine:
    """Create a PostgreSQL SQLAlchemy engine with conservative pooling and verify connectivity."""
    import time
    from sqlalchemy.exc import OperationalError

    normalized_url = normalize_postgres_url(pg_url)
    connect_args = build_postgres_connect_args(normalized_url)

    pg_engine = create_engine(
        normalized_url,
        pool_size=3,
        max_overflow=2,
        pool_timeout=15,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args=connect_args,
        future=True,
    )
    last_exc: Exception | None = None
    for attempt in range(4):
        try:
            with pg_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return pg_engine
        except OperationalError as exc:
            last_exc = exc
            msg = str(exc).lower()
            if ("max clients reached" in msg or "emaxconnsession" in msg) and attempt < 3:
                logger.warning(
                    "Supabase pooler busy (attempt %s/4); retrying in 2s...",
                    attempt + 1,
                )
                time.sleep(2)
                continue
            raise
    if last_exc is not None:
        raise last_exc
    return pg_engine


def create_database_engine(settings: Settings) -> Tuple[Engine, str]:
    """
    Create the database engine based on DATABASE_MODE and DATABASE_URL.

    Modes:
    - `sqlite`: Always use local SQLite.
    - `postgresql`: Require valid DATABASE_URL and live PostgreSQL connectivity.
      Never silently falls back to SQLite.
    - `auto`: Use PostgreSQL if DATABASE_URL is configured and reachable;
      otherwise fall back to SQLite with a warning.
    """
    mode = settings.database_mode.strip().lower()
    db_url = settings.database_url.strip()

    if mode not in ("auto", "sqlite", "postgresql"):
        raise ValueError(
            f"Unsupported DATABASE_MODE '{settings.database_mode}'. Expected 'auto', 'sqlite', or 'postgresql'."
        )

    if mode == "postgresql":
        if not db_url:
            raise RuntimeError(
                "DATABASE_MODE is set to 'postgresql', but DATABASE_URL is not configured."
            )
        try:
            pg_engine = _build_postgres_engine(db_url)
            logger.info("Connected to PostgreSQL database successfully (mode=postgresql).")
            return pg_engine, "postgresql"
        except Exception as exc:
            hint = ""
            if ".supabase.co" in db_url and "pooler.supabase.com" not in db_url:
                hint = (
                    " Direct Supabase host (db.<ref>.supabase.co) is IPv6-only and "
                    "unreachable from IPv4 hosts like Render; use the Supabase Session Pooler URI "
                    "(aws-0-<region>.pooler.supabase.com:5432) instead."
                )
            logger.error(
                "PostgreSQL connection failed in strict 'postgresql' mode (%s).%s",
                type(exc).__name__,
                hint,
            )
            raise RuntimeError(
                f"PostgreSQL connection failed ({type(exc).__name__}).{hint} Verify DATABASE_URL, SSL, and network access."
            ) from exc

    if mode == "auto" and db_url:
        try:
            pg_engine = _build_postgres_engine(db_url)
            logger.info("Connected to PostgreSQL database successfully (mode=auto).")
            return pg_engine, "postgresql"
        except Exception as exc:
            logger.warning(
                "Optional PostgreSQL connection unavailable (%s). Falling back to SQLite.",
                type(exc).__name__,
            )

    sqlite_engine = _build_sqlite_engine(settings.sqlite_path)
    logger.info("Using SQLite database (%s).", Path(settings.sqlite_path).name)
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


def verify_database_mode(db: Session) -> Tuple[str, bool]:
    """
    Verify live database connectivity and return `(actual_mode, connected)`.

    Never reports `'postgresql'` unless `SELECT 1` succeeds against the active bind.
    """
    dialect_mode = ACTIVE_DATABASE_MODE
    try:
        bind = db.get_bind()
        if bind is not None:
            dialect_name = bind.dialect.name.lower()
            if dialect_name.startswith("postgres"):
                dialect_mode = "postgresql"
            elif dialect_name == "sqlite":
                dialect_mode = "sqlite"
    except Exception:
        pass

    try:
        db.execute(text("SELECT 1"))
        return dialect_mode, True
    except Exception:
        if dialect_mode == "postgresql":
            return "unverified", False
        return dialect_mode, False


def _add_missing_columns(
    active_engine: Engine,
    inspector,
    table_name: str,
    column_defs: Dict[str, str],
) -> None:
    """Add any missing columns to an existing table (SQLite & PostgreSQL compatible)."""
    if table_name not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns(table_name)}
    statements = [
        f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"
        for col_name, col_type in column_defs.items()
        if col_name not in existing
    ]
    if not statements:
        return
    with active_engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))


def _ensure_user_auth_columns(target_engine: Engine | None = None) -> None:
    """Safely add new columns to existing tables when upgrading pre-existing databases."""
    active_engine = target_engine or engine
    inspector = inspect(active_engine)

    had_users = "users" in inspector.get_table_names()
    had_email = (
        had_users
        and "email" in {col["name"] for col in inspector.get_columns("users")}
    )

    _add_missing_columns(
        active_engine,
        inspector,
        "users",
        {
            "email": "VARCHAR(255)",
            "hashed_password": "VARCHAR(255)",
            "relationship_to_elder": "VARCHAR(64)",
            "address": "VARCHAR(255)",
            "emergency_contact_name": "VARCHAR(120)",
            "emergency_contact_phone": "VARCHAR(32)",
            "profile_completed": "BOOLEAN NOT NULL DEFAULT FALSE",
            "is_email_verified": "BOOLEAN NOT NULL DEFAULT TRUE",
            "updated_at": "TIMESTAMP",
        },
    )
    if had_users and not had_email:
        with active_engine.begin() as conn:
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email)"))

    _add_missing_columns(
        active_engine,
        inspector,
        "elder_profiles",
        {
            "age": "INTEGER",
            "date_of_birth": "VARCHAR(32)",
            "gender": "VARCHAR(32)",
            "phone_number": "VARCHAR(32)",
            "relationship_to_adult": "VARCHAR(64)",
            "address": "VARCHAR(255)",
            "medical_notes": "TEXT",
            "emergency_contact_name": "VARCHAR(120)",
            "emergency_contact_phone": "VARCHAR(32)",
            "sharing_enabled": "BOOLEAN NOT NULL DEFAULT TRUE",
            "updated_at": "TIMESTAMP",
        },
    )

    _add_missing_columns(
        active_engine,
        inspector,
        "pairing_sessions",
        {
            "claim_token_hash": "VARCHAR(128)",
            "session_claimed_at": "TIMESTAMP",
        },
    )

    _add_missing_columns(
        active_engine,
        inspector,
        "sos_incidents",
        {
            "contact_interval_sec_override": "INTEGER",
        },
    )

    _add_missing_columns(
        active_engine,
        inspector,
        "schedules",
        {
            "recurrence_type": "VARCHAR(24) NOT NULL DEFAULT 'DAILY'",
            "start_date": "DATE",
            "end_date": "DATE",
            "notes": "TEXT",
            "completed_at": "TIMESTAMP",
        },
    )

    _add_missing_columns(
        active_engine,
        inspector,
        "medicine_logs",
        {
            "delivery_status": "VARCHAR(40) NOT NULL DEFAULT 'scheduled'",
            "response_method": "VARCHAR(16)",
            "last_response_text": "VARCHAR(500)",
            "last_response_language": "VARCHAR(16)",
            "last_translated_response": "VARCHAR(500)",
            "triggered_at": "TIMESTAMP",
            "deferred_until": "TIMESTAMP",
            "attempt_count": "INTEGER NOT NULL DEFAULT 1",
            "missed_count": "INTEGER NOT NULL DEFAULT 0",
            "last_attempt_at": "TIMESTAMP",
            "displayed_at": "TIMESTAMP",
            "acknowledged_at": "TIMESTAMP",
            "delivery_event_id": "VARCHAR(80)",
        },
    )


def init_db(
    target_engine: Engine | None = None,
    session_factory: sessionmaker | None = None,
) -> None:
    """Initialize database tables and run idempotent deterministic demo seeding."""
    import app.models  # noqa: F401
    from app.seed import seed_demo_data

    active_engine = target_engine or engine
    active_session_factory = session_factory or (
        sessionmaker(autocommit=False, autoflush=False, bind=active_engine, future=True)
        if target_engine is not None
        else SessionLocal
    )

    Base.metadata.create_all(bind=active_engine)
    _ensure_user_auth_columns(active_engine)

    with active_session_factory() as db:
        seed_demo_data(db)
