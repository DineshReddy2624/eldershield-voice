"""In-process asyncio background scheduler polling persisted DB deadlines.

Requires running uvicorn with a single worker (`--workers 1`) so scheduler ticks
and the in-process SSE event bus operate safely without duplicate workers.
"""

import asyncio
from contextlib import contextmanager
import logging
import threading
from typing import Callable, Iterator, Optional

from app.config import Settings, get_settings
import app.database.session as session_module
from app.services import checkin_service, escalation, medicine_service

logger = logging.getLogger("eldershield.scheduler")

_scheduler_task: Optional[asyncio.Task[None]] = None
_stop_event: Optional[asyncio.Event] = None
_tick_lock = threading.Lock()
_ticks_paused = False


def is_running() -> bool:
    """Return True when the in-process background scheduler task is active."""
    return _scheduler_task is not None and not _scheduler_task.done()


@contextmanager
def pause_ticks() -> Iterator[None]:
    """Pause and serialize scheduler ticks during demo database reset."""
    global _ticks_paused
    with _tick_lock:
        _ticks_paused = True
        try:
            yield
        finally:
            _ticks_paused = False


def run_once(settings: Optional[Settings] = None) -> None:
    """Open a fresh DB session and run escalation, medicine, and check-in ticks safely."""
    active_settings = settings or get_settings()
    tick_steps: tuple[tuple[str, Callable[..., object]], ...] = (
        ("escalation", escalation.tick),
        ("medicine", medicine_service.tick),
        ("checkin", checkin_service.tick),
    )
    with _tick_lock:
        if _ticks_paused:
            return
        with session_module.SessionLocal() as db:
            for step_name, tick_fn in tick_steps:
                try:
                    tick_fn(db=db, settings=active_settings)
                except Exception as exc:
                    try:
                        db.rollback()
                    except Exception:
                        pass
                    logger.error(
                        "Scheduler %s tick encountered an error (%s).",
                        step_name,
                        type(exc).__name__,
                    )


async def run_forever(
    stop_event: Optional[asyncio.Event] = None,
    settings: Optional[Settings] = None,
    poll_seconds: Optional[float] = None,
) -> None:
    """
    Poll persisted workflow deadlines every SCHEDULER_POLL_SEC until stopped or cancelled.

    Offloads synchronous SQLAlchemy work to a thread via `asyncio.to_thread` so the
    FastAPI event loop stays responsive.
    """
    active_settings = settings or get_settings()
    interval = (
        float(poll_seconds)
        if poll_seconds is not None
        else max(float(active_settings.scheduler_poll_sec), 0.1)
    )
    signal = stop_event or asyncio.Event()

    while not signal.is_set():
        await asyncio.to_thread(run_once, active_settings)
        if signal.is_set():
            break
        try:
            await asyncio.wait_for(signal.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue


def start_scheduler(settings: Optional[Settings] = None) -> Optional[asyncio.Task[None]]:
    """Start the background scheduler task when SCHEDULER_ENABLED is true."""
    global _scheduler_task, _stop_event

    active_settings = settings or get_settings()
    if not active_settings.scheduler_enabled:
        _scheduler_task = None
        _stop_event = None
        return None

    if is_running():
        return _scheduler_task

    _stop_event = asyncio.Event()
    _scheduler_task = asyncio.create_task(
        run_forever(stop_event=_stop_event, settings=active_settings),
        name="eldershield-scheduler",
    )
    return _scheduler_task


async def stop_scheduler() -> None:
    """Signal and cleanly await cancellation of the background scheduler task."""
    global _scheduler_task, _stop_event

    task = _scheduler_task
    signal = _stop_event
    _scheduler_task = None
    _stop_event = None

    if signal is not None:
        signal.set()

    if task is None:
        return

    if not task.done():
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=2.0)
        except asyncio.TimeoutError:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
    else:
        try:
            await task
        except asyncio.CancelledError:
            pass
