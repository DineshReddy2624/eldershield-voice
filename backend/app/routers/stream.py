"""Server-Sent Events (SSE) live dashboard stream endpoint."""

import asyncio
import json
from typing import AsyncIterator

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import ElderProfile
from app.services import events
from app.services.elder_service import get_elder_access

HEARTBEAT_INTERVAL_SEC = 15.0

router = APIRouter(prefix="/api", tags=["Stream"])


@router.get("/stream/{elder_id}")
async def stream_elder_events(
    request: Request,
    elder: ElderProfile = Depends(get_elder_access),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """
    Stream live SSE events (`sos_update`, `incident_event`, `medicine_update`,
    `checkin_update`) for an elder.

    Browser `EventSource` cannot send custom `Authorization` headers; Demo Mode
    permits unauthenticated access to the seeded demo elder, while non-demo access
    requires `fetch`-based streaming with Bearer auth or REST polling fallback.
    """
    resolved_elder_id = elder.id
    # Release the DB session back to the pool before starting the long-lived SSE stream.
    db.close()

    async def event_generator() -> AsyncIterator[str]:
        queue = events.subscribe(resolved_elder_id)
        try:
            yield ": connected\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event_data = await asyncio.wait_for(
                        queue.get(), timeout=HEARTBEAT_INTERVAL_SEC
                    )
                    event_type = event_data.get("type", "message")
                    yield f"event: {event_type}\ndata: {json.dumps(event_data)}\n\n"
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            events.unsubscribe(resolved_elder_id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
