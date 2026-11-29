"""Thread-safe in-process SSE event bus keyed by elder_id.

Requires single-worker execution (`--workers 1`) because subscriber queues
and the captured asyncio event loop live in process memory.
"""

import asyncio
from collections.abc import Mapping
import threading
from typing import Any, Dict, Optional, Set

from app.core.time import utcnow
from app.schemas.events import SSEEventEnvelope

MAX_QUEUE_SIZE = 64

_SENSITIVE_KEYS = frozenset(
    {
        "phone",
        "phone_number",
        "token",
        "raw_token",
        "token_hash",
        "ack_link",
        "ack_url",
        "password",
        "hashed_password",
    }
)

_lock = threading.Lock()
_loop: Optional[asyncio.AbstractEventLoop] = None
_subscribers: Dict[int, Set[asyncio.Queue[Dict[str, Any]]]] = {}


def set_event_loop(loop: asyncio.AbstractEventLoop) -> None:
    """Capture the running FastAPI asyncio event loop at startup."""
    global _loop
    with _lock:
        _loop = loop


def clear_event_loop() -> None:
    """Clear the captured event loop reference on shutdown."""
    global _loop
    with _lock:
        _loop = None


def _sanitize_value(value: Any) -> Any:
    """Recursively strip phone numbers, tokens, and secrets from SSE payloads."""
    if isinstance(value, Mapping):
        return {
            str(k): _sanitize_value(v)
            for k, v in value.items()
            if str(k).lower() not in _SENSITIVE_KEYS
        }
    if isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    return value


def subscribe(elder_id: int, maxsize: int = MAX_QUEUE_SIZE) -> asyncio.Queue[Dict[str, Any]]:
    """Register a bounded asyncio.Queue for an elder's SSE stream."""
    global _loop
    queue: asyncio.Queue[Dict[str, Any]] = asyncio.Queue(maxsize=maxsize)
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        running = None

    with _lock:
        if running is not None and (_loop is None or _loop.is_closed()):
            _loop = running
        _subscribers.setdefault(elder_id, set()).add(queue)
    return queue


def unsubscribe(elder_id: int, queue: asyncio.Queue[Dict[str, Any]]) -> None:
    """Remove a subscriber queue on SSE client disconnect."""
    with _lock:
        queues = _subscribers.get(elder_id)
        if not queues:
            return
        queues.discard(queue)
        if not queues:
            _subscribers.pop(elder_id, None)


def subscriber_count(elder_id: int) -> int:
    """Return active subscriber queue count for an elder (used for monitoring/tests)."""
    with _lock:
        return len(_subscribers.get(elder_id, ()))


def _drain_and_reopen_on_loop() -> None:
    """Clear stale items from every active subscriber queue while keeping streams open."""
    with _lock:
        all_queues = [q for queues in _subscribers.values() for q in queues]
    for queue in all_queues:
        while True:
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                break


def reset_streams() -> None:
    """Safely clear pending SSE items and keep active subscriber queues ready after demo reset."""
    with _lock:
        target_loop = _loop
        has_any = any(_subscribers.values())

    if not has_any:
        return

    if target_loop is None or target_loop.is_closed():
        _drain_and_reopen_on_loop()
        return

    try:
        current_loop = asyncio.get_running_loop()
    except RuntimeError:
        current_loop = None

    if current_loop is target_loop:
        _drain_and_reopen_on_loop()
    else:
        done = threading.Event()

        def _run_and_signal() -> None:
            try:
                _drain_and_reopen_on_loop()
            finally:
                done.set()

        try:
            target_loop.call_soon_threadsafe(_run_and_signal)
            done.wait(timeout=1.0)
        except RuntimeError:
            _drain_and_reopen_on_loop()


def _enqueue_on_loop(elder_id: int, event_data: Dict[str, Any]) -> None:
    """Enqueue an SSE envelope onto all queues for `elder_id`, dropping oldest on overflow."""
    with _lock:
        queues = list(_subscribers.get(elder_id, ()))
    for queue in queues:
        if queue.full():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            queue.put_nowait(event_data)
        except asyncio.QueueFull:
            pass


def publish(
    elder_id: int,
    event_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> None:
    """
    Publish an SSE event envelope safely from async handlers, sync routes, or worker threads.

    Strips phone numbers and tokens from payloads before delivering to SSE queues.
    """
    clean_payload = _sanitize_value(payload or {})
    envelope = SSEEventEnvelope(
        type=event_type,
        payload=clean_payload,
        ts=utcnow(),
    )
    event_data = envelope.model_dump(mode="json")

    with _lock:
        target_loop = _loop
        has_subscribers = bool(_subscribers.get(elder_id))

    if not has_subscribers or target_loop is None or target_loop.is_closed():
        return

    try:
        current_loop = asyncio.get_running_loop()
    except RuntimeError:
        current_loop = None

    if current_loop is target_loop:
        _enqueue_on_loop(elder_id, event_data)
    else:
        try:
            target_loop.call_soon_threadsafe(_enqueue_on_loop, elder_id, event_data)
        except RuntimeError:
            pass
