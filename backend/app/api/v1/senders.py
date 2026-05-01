"""
Sender Endpoints — the core of the application.

Provides:
  GET    /senders                        → paginated sender list
  GET    /senders/{id}/unsubscribe-info  → unsubscribe detection
  POST   /senders/{id}/mark-all-read     → bulk mark emails as read
  POST   /senders/{id}/delete-all        → bulk trash emails
  POST   /senders/undo/{token}           → undo a bulk action
"""

import asyncio
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.cache.undo_store import (
    UNDO_TTL_SECONDS,
    get_and_delete_undo_token,
    store_undo_token,
)
from app.db.session import get_db
from app.models import EmailMessage, Sender, User
from app.schemas.sender import (
    BiasRequest,
    BiasResponse,
    BulkActionResponse,
    SenderListItem,
    SenderListResponse,
    UndoResponse,
    UnsubscribeInfoResponse,
)
from app.services.gmail_client import GmailClient
from app.services.sender_aggregation import SenderAggregationService
from app.services.unsubscribe import UnsubscribeService

router = APIRouter()


# =================================================================
# GET /senders — Sender List (primary page)
# =================================================================
@router.get("", response_model=SenderListResponse)
async def list_senders(
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
    search: str | None = Query(None, max_length=200, description="Search by name or email"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Get paginated list of senders, sorted by unread count (descending).

    Each sender includes:
    - unread_display: "42" or "99+"
    - has_priority: true if any email has importance_score >= 0.7
    - has_unsubscribe: true if any email has a List-Unsubscribe header
    """
    svc = SenderAggregationService(db)
    senders, total, unsub_ids = await svc.get_sender_list(
        user_id=current_user.id,
        page=page,
        page_size=page_size,
        search=search,
    )

    # Build response items with computed fields
    items = []
    for sender in senders:
        item = SenderListItem.model_validate(sender)
        # Manually set has_unsubscribe (it's not on the model, it's computed)
        item.has_unsubscribe = sender.id in unsub_ids
        items.append(item)

    total_pages = (total + page_size - 1) // page_size if total > 0 else 0

    return SenderListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


# =================================================================
# POST /senders/{sender_id}/bias — adjust importance bias
# =================================================================
@router.post("/{sender_id}/bias", response_model=BiasResponse)
async def adjust_bias(
    sender_id: str,
    body: BiasRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Nudge the importance bias for a sender up or down.

    Each call shifts bias by ±0.05, clamped to [-0.3, +0.3].
    The bias is added to the base importance_score at query time,
    so it affects ranking and priority display immediately.
    """
    sender = await _get_sender_or_404(db, sender_id, current_user.id)
    step = 0.1 if body.direction == "up" else -0.1
    new_bias = round(max(-0.3, min(0.3, (sender.importance_bias or 0.0) + step)), 2)
    await db.execute(
        update(Sender)
        .where(Sender.id == sender_id)
        .values(importance_bias=new_bias)
    )
    await db.flush()
    return BiasResponse(importance_bias=new_bias)


# =================================================================
# GET /senders/{sender_id}/unsubscribe-info
# =================================================================
@router.get("/{sender_id}/unsubscribe-info", response_model=UnsubscribeInfoResponse)
async def get_unsubscribe_info(
    sender_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Get unsubscribe URL for a sender (if available).

    Looks at the most recent email with a List-Unsubscribe header.
    The frontend opens the URL in a new tab — we never auto-submit.
    """
    # Verify the sender belongs to this user
    await _get_sender_or_404(db, sender_id, current_user.id)

    svc = UnsubscribeService(db, user=current_user)
    info = await svc.get_unsubscribe_info(sender_id)
    return UnsubscribeInfoResponse(**info)


# =================================================================
# POST /senders/{sender_id}/mark-all-read
# =================================================================
@router.post("/{sender_id}/mark-all-read", response_model=BulkActionResponse)
async def mark_all_read(
    sender_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Mark all unread emails from this sender as read.

    Updates both:
    1. Gmail (removes UNREAD label via batch API)
    2. Local database (sets is_read=True)

    Returns an undo token valid for 30 seconds.
    """
    await _get_sender_or_404(db, sender_id, current_user.id)

    # Find all unread, non-deleted emails from this sender
    result = await db.execute(
        select(EmailMessage).where(
            EmailMessage.sender_id == sender_id,
            EmailMessage.user_id == current_user.id,
            EmailMessage.is_read == False,  # noqa: E712
            EmailMessage.is_deleted == False,  # noqa: E712
        )
    )
    emails = result.scalars().all()

    if not emails:
        return BulkActionResponse(updated_count=0)

    gmail_ids = [e.gmail_message_id for e in emails]
    local_ids = [str(e.id) for e in emails]

    # --- Update Gmail ---
    # Remove UNREAD label in batches of 1000 (Gmail's limit per call)
    gmail = GmailClient(
        current_user.access_token,
        current_user.refresh_token,
        current_user.token_expiry,
    )
    for i in range(0, len(gmail_ids), 1000):
        chunk = gmail_ids[i : i + 1000]
        await asyncio.to_thread(
            gmail.batch_modify, chunk, remove_labels=["UNREAD"]
        )

    # --- Update local database ---
    await db.execute(
        update(EmailMessage)
        .where(EmailMessage.id.in_([e.id for e in emails]))
        .values(is_read=True)
    )

    # Refresh sender stats (unread count will decrease)
    svc = SenderAggregationService(db)
    await svc.refresh_sender_stats(sender_id)

    # --- Create undo token ---
    undo_token = await store_undo_token({
        "action": "mark_read",
        "email_ids": local_ids,
        "gmail_ids": gmail_ids,
        "sender_id": sender_id,
        "user_id": str(current_user.id),
    })

    return BulkActionResponse(
        updated_count=len(emails),
        undo_token=undo_token,
        undo_expires_at=datetime.now(timezone.utc)
        + timedelta(seconds=UNDO_TTL_SECONDS),
    )


# =================================================================
# POST /senders/{sender_id}/delete-all
# =================================================================
@router.post("/{sender_id}/delete-all", response_model=BulkActionResponse)
async def delete_all(
    sender_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Delete (trash) all emails from this sender.

    Moves emails to Gmail's Trash and marks them as is_deleted=True locally.
    Returns an undo token valid for 30 seconds.
    """
    await _get_sender_or_404(db, sender_id, current_user.id)

    # Find all non-deleted emails from this sender
    result = await db.execute(
        select(EmailMessage).where(
            EmailMessage.sender_id == sender_id,
            EmailMessage.user_id == current_user.id,
            EmailMessage.is_deleted == False,  # noqa: E712
        )
    )
    emails = result.scalars().all()

    if not emails:
        return BulkActionResponse(deleted_count=0)

    gmail_ids = [e.gmail_message_id for e in emails]
    local_ids = [str(e.id) for e in emails]

    # --- Trash in Gmail ---
    gmail = GmailClient(
        current_user.access_token,
        current_user.refresh_token,
        current_user.token_expiry,
    )
    for i in range(0, len(gmail_ids), 1000):
        chunk = gmail_ids[i : i + 1000]
        await asyncio.to_thread(gmail.batch_trash, chunk)

    # --- Soft delete locally ---
    await db.execute(
        update(EmailMessage)
        .where(EmailMessage.id.in_([e.id for e in emails]))
        .values(is_deleted=True)
    )

    # Refresh sender stats
    svc = SenderAggregationService(db)
    await svc.refresh_sender_stats(sender_id)

    # --- Create undo token ---
    undo_token = await store_undo_token({
        "action": "delete_all",
        "email_ids": local_ids,
        "gmail_ids": gmail_ids,
        "sender_id": sender_id,
        "user_id": str(current_user.id),
    })

    return BulkActionResponse(
        deleted_count=len(emails),
        undo_token=undo_token,
        undo_expires_at=datetime.now(timezone.utc)
        + timedelta(seconds=UNDO_TTL_SECONDS),
    )


# =================================================================
# POST /senders/undo/{token} — Undo a bulk action
# =================================================================
@router.post("/undo/{token}", response_model=UndoResponse)
async def undo_action(
    token: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Undo a bulk action using the undo token.

    The token is single-use and expires after 30 seconds.
    """
    # Fetch and consume the undo token from Redis
    data = await get_and_delete_undo_token(token)

    if not data:
        return UndoResponse(status="expired", affected_count=0)

    # Verify the undo belongs to this user
    if data.get("user_id") != str(current_user.id):
        return UndoResponse(status="expired", affected_count=0)

    gmail = GmailClient(
        current_user.access_token,
        current_user.refresh_token,
        current_user.token_expiry,
    )

    action = data["action"]
    gmail_ids = data["gmail_ids"]
    email_ids = data["email_ids"]
    sender_id = data["sender_id"]

    if action == "mark_read":
        # Undo: mark emails as UNREAD again
        for i in range(0, len(gmail_ids), 1000):
            chunk = gmail_ids[i : i + 1000]
            await asyncio.to_thread(
                gmail.batch_modify, chunk, add_labels=["UNREAD"]
            )
        await db.execute(
            update(EmailMessage)
            .where(EmailMessage.id.in_(email_ids))
            .values(is_read=False)
        )

    elif action == "delete_all":
        # Undo: untrash emails (move back to inbox)
        for i in range(0, len(gmail_ids), 1000):
            chunk = gmail_ids[i : i + 1000]
            await asyncio.to_thread(gmail.batch_untrash, chunk)
        await db.execute(
            update(EmailMessage)
            .where(EmailMessage.id.in_(email_ids))
            .values(is_deleted=False)
        )

    # Refresh sender stats after undo
    svc = SenderAggregationService(db)
    await svc.refresh_sender_stats(sender_id)

    return UndoResponse(status="reverted", affected_count=len(email_ids))


# =================================================================
# Helper
# =================================================================
async def _get_sender_or_404(
    db: AsyncSession, sender_id: str, user_id
) -> Sender:
    """Fetch a sender and verify it belongs to the current user."""
    result = await db.execute(
        select(Sender).where(
            Sender.id == sender_id,
            Sender.user_id == user_id,
        )
    )
    sender = result.scalar_one_or_none()
    if not sender:
        raise HTTPException(status_code=404, detail="Sender not found")
    return sender
