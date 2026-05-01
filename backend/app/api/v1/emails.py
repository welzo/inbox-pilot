"""
Email Endpoints — viewing emails for a sender and the important emails list.

Provides:
  GET  /emails/sender/{sender_id}       → emails from a specific sender (detail page)
  GET  /emails/important                → emails at or above the 0.7 importance threshold
  POST /emails/{id}/mark-important      → star + force score >= 0.8 + sender bias +0.1
  POST /emails/{id}/mark-not-important  → cap score at 0.65 + sender bias -0.1 (undoable)
  POST /emails/{id}/mark-read           → mark as read in Gmail + local DB
  POST /emails/undo/{token}             → undo a mark-not-important action
"""

import asyncio
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import asc, desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.cache.undo_store import (
    UNDO_TTL_SECONDS,
    get_and_delete_undo_token,
    store_undo_token,
)
from app.db.session import get_db
from app.models import EmailMessage, Sender, User
from app.schemas.email_message import (
    EmailActionResponse,
    EmailListItem,
    EmailListResponse,
    SenderWithEmailsResponse,
)
from app.schemas.sender import SenderListItem
from app.services.gmail_client import GmailClient


def _apply_bias(item: EmailListItem, bias: float) -> EmailListItem:
    """Add sender bias to importance_score, clamped to [0.0, 1.0]."""
    if item.importance_score is not None:
        item.importance_score = round(max(0.0, min(1.0, item.importance_score + bias)), 2)
    return item

router = APIRouter()


# =================================================================
# GET /emails/sender/{sender_id} — Sender Detail Page
# =================================================================
@router.get("/sender/{sender_id}", response_model=SenderWithEmailsResponse)
async def list_sender_emails(
    sender_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Get emails from a specific sender with sender info.

    Default sort order (as specified in requirements):
      1. High importance score first (DESC)
      2. Unread before read (ASC — False < True, so unread comes first)
      3. Newest first (DESC)

    This sort order ensures the user sees the most important/actionable
    emails at the top of the list.
    """
    # Verify the sender belongs to this user
    result = await db.execute(
        select(Sender).where(
            Sender.id == sender_id,
            Sender.user_id == current_user.id,
        )
    )
    sender = result.scalar_one_or_none()
    if not sender:
        raise HTTPException(status_code=404, detail="Sender not found")

    # Base query: non-deleted emails from this sender
    base_q = select(EmailMessage).where(
        EmailMessage.sender_id == sender_id,
        EmailMessage.is_deleted == False,  # noqa: E712
    )

    # Count total
    total = (
        await db.execute(select(func.count()).select_from(base_q.subquery()))
    ).scalar() or 0

    # Apply sort: high-priority → unread → newest
    # importance_score DESC NULLS LAST: scored emails first, highest score on top
    # is_read ASC: unread (False=0) before read (True=1)
    # received_at DESC: newest first
    emails_q = (
        base_q.order_by(
            desc(EmailMessage.importance_score).nullslast(),
            asc(EmailMessage.is_read),
            desc(EmailMessage.received_at),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    result = await db.execute(emails_q)
    emails = result.scalars().all()

    total_pages = (total + page_size - 1) // page_size if total > 0 else 0

    # Check if sender has unsubscribe capability
    unsub_count = (
        await db.execute(
            select(func.count()).where(
                EmailMessage.sender_id == sender_id,
                EmailMessage.has_list_unsubscribe == True,  # noqa: E712
            )
        )
    ).scalar() or 0

    sender_item = SenderListItem.model_validate(sender)
    sender_item.has_unsubscribe = unsub_count > 0

    bias = sender.importance_bias or 0.0
    email_items = [
        _apply_bias(EmailListItem.model_validate(e), bias) for e in emails
    ]

    return SenderWithEmailsResponse(
        sender=sender_item,
        emails=EmailListResponse(
            items=email_items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


# =================================================================
# GET /emails/important — Important Emails View
# =================================================================
@router.get("/important", response_model=EmailListResponse)
async def list_important_emails(
    limit: int = Query(50, ge=1, le=200, description="Number of emails to return"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Get emails whose adjusted score (importance_score + sender_bias) >= 0.7.

    Sorted highest-adjusted-score first. Returned scores reflect the bias.
    """
    bias_col = func.coalesce(Sender.importance_bias, 0.0)
    score_col = func.coalesce(EmailMessage.importance_score, 0.0)

    query = (
        select(EmailMessage, bias_col.label("sender_bias"))
        .join(Sender, EmailMessage.sender_id == Sender.id)
        .where(
            EmailMessage.user_id == current_user.id,
            EmailMessage.is_deleted == False,  # noqa: E712
            EmailMessage.importance_score.isnot(None),
            (score_col + bias_col) >= 0.7,
        )
        .order_by(desc(score_col + bias_col))
        .limit(limit)
    )

    result = await db.execute(query)
    rows = result.all()

    items = [
        _apply_bias(EmailListItem.model_validate(email), float(bias))
        for email, bias in rows
    ]

    return EmailListResponse(
        items=items,
        total=len(items),
        page=1,
        page_size=limit,
        total_pages=1,
    )


# =================================================================
# POST /emails/undo/{token} — Undo mark-not-important
# (must be registered BEFORE /{email_id}/... to avoid routing conflict)
# =================================================================
@router.post("/undo/{token}")
async def undo_email_action(
    token: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = await get_and_delete_undo_token(token)
    if not data or data.get("user_id") != str(current_user.id):
        return {"status": "expired"}

    if data["action"] == "mark_not_important":
        await db.execute(
            update(EmailMessage)
            .where(EmailMessage.id == data["email_id"])
            .values(importance_score=data["original_score"])
        )
        await db.execute(
            update(Sender)
            .where(Sender.id == data["sender_id"])
            .values(importance_bias=data["original_bias"])
        )
        await db.flush()

    return {"status": "reverted"}


# =================================================================
# POST /emails/{email_id}/mark-important
# =================================================================
@router.post("/{email_id}/mark-important", response_model=EmailActionResponse)
async def mark_important(
    email_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Mark an email as important:
    - Add Gmail STARRED label
    - Force importance_score >= 0.8
    - Apply +0.1 sender bias (clamped to +0.3)
    """
    email, sender = await _get_email_and_sender_or_404(db, email_id, current_user.id)

    # --- Gmail: add STARRED ---
    gmail = GmailClient(
        current_user.access_token,
        current_user.refresh_token,
        current_user.token_expiry,
    )
    await asyncio.to_thread(
        gmail.batch_modify, [email.gmail_message_id], add_labels=["STARRED"]
    )

    # --- Local: force score >= 0.8 ---
    new_score = max(email.importance_score or 0.0, 0.8)
    new_labels = list(set((email.label_ids or []) + ["STARRED"]))
    await db.execute(
        update(EmailMessage)
        .where(EmailMessage.id == email_id)
        .values(importance_score=new_score, label_ids=new_labels)
    )

    # --- Sender bias +0.1 ---
    new_bias = round(min(0.3, (sender.importance_bias or 0.0) + 0.1), 2)
    await db.execute(
        update(Sender).where(Sender.id == sender.id).values(importance_bias=new_bias)
    )
    await db.flush()

    return EmailActionResponse()


# =================================================================
# POST /emails/{email_id}/mark-not-important
# =================================================================
@router.post("/{email_id}/mark-not-important", response_model=EmailActionResponse)
async def mark_not_important(
    email_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Mark an email as not important:
    - Cap importance_score at 0.65
    - Apply -0.1 sender bias (clamped to -0.3)
    - Returns an undo token valid for 30 seconds
    """
    email, sender = await _get_email_and_sender_or_404(db, email_id, current_user.id)

    original_score = email.importance_score
    original_bias = sender.importance_bias or 0.0

    # Cap score — don't push it below typical marketing level
    new_score = min(original_score or 0.65, 0.65)
    await db.execute(
        update(EmailMessage)
        .where(EmailMessage.id == email_id)
        .values(importance_score=new_score)
    )

    new_bias = round(max(-0.3, original_bias - 0.1), 2)
    await db.execute(
        update(Sender).where(Sender.id == sender.id).values(importance_bias=new_bias)
    )
    await db.flush()

    undo_token = await store_undo_token({
        "action": "mark_not_important",
        "email_id": str(email_id),
        "sender_id": str(sender.id),
        "original_score": original_score,
        "original_bias": original_bias,
        "user_id": str(current_user.id),
    })

    return EmailActionResponse(
        undo_token=undo_token,
        undo_expires_at=datetime.now(timezone.utc) + timedelta(seconds=UNDO_TTL_SECONDS),
    )


# =================================================================
# POST /emails/{email_id}/mark-read
# =================================================================
@router.post("/{email_id}/mark-read", response_model=EmailActionResponse)
async def mark_email_read(
    email_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Mark a single email as read in Gmail and local DB.
    Called when the user clicks an email row to open it in Gmail.
    """
    email, sender = await _get_email_and_sender_or_404(db, email_id, current_user.id)

    if email.is_read:
        return EmailActionResponse()

    gmail = GmailClient(
        current_user.access_token,
        current_user.refresh_token,
        current_user.token_expiry,
    )
    await asyncio.to_thread(
        gmail.batch_modify, [email.gmail_message_id], remove_labels=["UNREAD"]
    )

    await db.execute(
        update(EmailMessage).where(EmailMessage.id == email_id).values(is_read=True)
    )
    # Refresh unread count on the sender
    from app.services.sender_aggregation import SenderAggregationService
    svc = SenderAggregationService(db)
    await svc.refresh_sender_stats(str(sender.id))

    return EmailActionResponse()


# =================================================================
# Helper
# =================================================================
async def _get_email_and_sender_or_404(
    db: AsyncSession, email_id: str, user_id
) -> tuple[EmailMessage, Sender]:
    result = await db.execute(
        select(EmailMessage, Sender)
        .join(Sender, EmailMessage.sender_id == Sender.id)
        .where(
            EmailMessage.id == email_id,
            EmailMessage.user_id == user_id,
            EmailMessage.is_deleted == False,  # noqa: E712
        )
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Email not found")
    return row[0], row[1]
