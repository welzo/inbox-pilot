"""
Sync endpoints.

  GET  /sync/stream?mode=auto&max_results=1000   — SSE stream, main sync
  GET  /sync/status                              — sync state (has_synced, timestamps)
  POST /sync/resync?max_results=1000             — full resync, debug only

mode values:
  auto       → initial if never synced, else incremental
  load_more  → fetch older emails before oldest_synced_at
"""

import asyncio
import json

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import User
from app.services.gmail_sync import GmailSyncService

router = APIRouter()

_VALID_LIMITS = {500, 1000, 2000, 3000}
_VALID_MODES = {"auto", "load_more"}


@router.get("/status")
async def sync_status(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return current sync state so the frontend can show/hide Load More."""
    return {
        "has_synced": current_user.last_synced_at is not None,
        "last_synced_at": current_user.last_synced_at,
        "oldest_synced_at": current_user.oldest_synced_at,
    }


@router.get("/stream")
async def sync_stream(
    mode: str = Query("auto", description="auto | load_more"),
    max_results: int = Query(1000, description="Max emails for initial sync or load_more"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    SSE endpoint — runs sync and streams progress events.

    Event format:
        data: {"phase": "fetching_ids"}
        data: {"phase": "fetching", "done": 40, "total": 500}
        data: {"phase": "saving",   "done": 100, "total": 500}
        data: {"phase": "reconciling"}
        data: {"phase": "scoring"}
        data: {"phase": "finishing"}
        data: {"phase": "done", "mode": "incremental", "messages_synced": 12}
        data: {"phase": "error", "message": "..."}
    """
    safe_mode = mode if mode in _VALID_MODES else "auto"
    safe_limit = max_results if max_results in _VALID_LIMITS else 1000

    queue: asyncio.Queue[dict | None] = asyncio.Queue()

    async def progress(event: dict) -> None:
        await queue.put(event)

    async def run_sync() -> None:
        try:
            svc = GmailSyncService(db, current_user)
            await svc.run(mode=safe_mode, max_results=safe_limit, progress_callback=progress)
        except Exception as exc:
            await queue.put({"phase": "error", "message": str(exc)})
        finally:
            await queue.put(None)  # sentinel → close stream

    async def event_generator():
        task = asyncio.create_task(run_sync())
        try:
            while True:
                event = await queue.get()
                if event is None:
                    break
                yield f"data: {json.dumps(event)}\n\n"
        finally:
            task.cancel()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/resync")
async def resync(
    max_results: int = Query(1000, description="Max emails to fetch"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Full resync — resets sync state and re-fetches from scratch.
    Debug/admin only. Not exposed in the main UI.
    """
    safe_limit = max_results if max_results in _VALID_LIMITS else 1000
    svc = GmailSyncService(db, current_user)
    return await svc.run(mode="resync", max_results=safe_limit)
