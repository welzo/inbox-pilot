"""
Sender Aggregation Service — queries for the sender list page.

This module provides:
- get_sender_list(): paginated sender query with sorting and search
- refresh_sender_stats(): update denormalized counts on a sender row

The sender list is the primary view of the application. It shows all senders
sorted by unread count (descending), with each sender's stats pre-computed
for fast rendering.
"""

from sqlalchemy import desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import EmailMessage, Sender


class SenderAggregationService:
    """Handles sender list queries and stats management."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_sender_list(
        self,
        user_id,
        page: int = 1,
        page_size: int = 50,
        search: str | None = None,
    ) -> tuple[list[Sender], int, set]:
        """
        Fetch paginated sender list sorted by unread count (descending).

        Args:
            user_id:   the current user's ID
            page:      page number (1-based)
            page_size: items per page
            search:    optional search string (filters by email or display name)

        Returns:
            (senders, total_count, set_of_sender_ids_with_unsubscribe)
        """
        # Base query: all senders for this user
        query = select(Sender).where(Sender.user_id == user_id)

        # Optional search filter
        if search:
            pattern = f"%{search}%"
            query = query.where(
                Sender.email_address.ilike(pattern)
                | Sender.display_name.ilike(pattern)
            )

        # Count total results (for pagination)
        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar() or 0

        # Sort by unread count descending (most unread first),
        # then by last email date (most recent first)
        query = query.order_by(
            desc(Sender.unread_count),
            desc(Sender.last_email_at),
        )

        # Pagination
        query = query.offset((page - 1) * page_size).limit(page_size)

        result = await self.db.execute(query)
        senders = list(result.scalars().all())

        # Find which senders have at least one email with List-Unsubscribe
        unsub_sender_ids: set = set()
        sender_ids = [s.id for s in senders]
        if sender_ids:
            unsub_q = (
                select(EmailMessage.sender_id)
                .where(
                    EmailMessage.sender_id.in_(sender_ids),
                    EmailMessage.has_list_unsubscribe == True,  # noqa: E712
                )
                .group_by(EmailMessage.sender_id)
            )
            unsub_result = await self.db.execute(unsub_q)
            unsub_sender_ids = {row[0] for row in unsub_result}

        return senders, total, unsub_sender_ids

    async def refresh_sender_stats(self, sender_id) -> None:
        """
        Recalculate and update the denormalized stats on a Sender row.

        Called after bulk actions (mark read, delete) to keep counts accurate.
        """
        # Count unread (non-deleted) emails
        unread = (
            await self.db.execute(
                select(func.count()).where(
                    EmailMessage.sender_id == sender_id,
                    EmailMessage.is_read == False,  # noqa: E712
                    EmailMessage.is_deleted == False,  # noqa: E712
                )
            )
        ).scalar() or 0

        # Count total (non-deleted) emails
        total = (
            await self.db.execute(
                select(func.count()).where(
                    EmailMessage.sender_id == sender_id,
                    EmailMessage.is_deleted == False,  # noqa: E712
                )
            )
        ).scalar() or 0

        # Max importance score
        max_imp = (
            await self.db.execute(
                select(func.max(EmailMessage.importance_score)).where(
                    EmailMessage.sender_id == sender_id,
                    EmailMessage.is_deleted == False,  # noqa: E712
                )
            )
        ).scalar() or 0.0

        # Most recent email date
        last_email = (
            await self.db.execute(
                select(func.max(EmailMessage.received_at)).where(
                    EmailMessage.sender_id == sender_id,
                    EmailMessage.is_deleted == False,  # noqa: E712
                )
            )
        ).scalar()

        # Write updated stats
        await self.db.execute(
            update(Sender)
            .where(Sender.id == sender_id)
            .values(
                unread_count=unread,
                total_count=total,
                max_importance_score=max_imp,
                last_email_at=last_email,
            )
        )
