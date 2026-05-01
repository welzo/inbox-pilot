"""
Unsubscribe Detection Service.

Three-tier strategy (each tier only runs if the previous found nothing):

  Tier 1 — DB lookup: most recent email with has_list_unsubscribe=True
            (populated during sync from the List-Unsubscribe header or snippet
            keyword heuristic).  Fast, zero API calls.

  Tier 2 — Full body scan: fetch the most recent email's HTML body from Gmail
            and scan <a href> tags for unsubscribe keywords.  One API call,
            only triggered on demand when the user clicks the Unsub button.
            Covers senders that put the link in the body but skip the header.

  Tier 3 — Nothing found.

The frontend NEVER auto-submits unsubscribe requests — it only opens the URL
in a new tab for the user to complete manually.
"""

import asyncio

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import EmailMessage, User
from app.services.gmail_client import GmailClient


class UnsubscribeService:
    """Finds unsubscribe info for a sender."""

    def __init__(self, db: AsyncSession, user: User | None = None):
        self.db = db
        self.user = user

    async def get_unsubscribe_info(self, sender_id) -> dict:
        """
        Return unsubscribe info, trying each tier in order.

        Returns:
            {
                "has_unsubscribe": bool,
                "unsubscribe_url": str | None,
                "source": "list_unsubscribe_header" | "body_scan" | None
            }
        """
        # --- Tier 1: stored header/snippet detection ---
        result = await self.db.execute(
            select(EmailMessage)
            .where(
                EmailMessage.sender_id == sender_id,
                EmailMessage.has_list_unsubscribe == True,  # noqa: E712
                EmailMessage.is_deleted == False,  # noqa: E712
            )
            .order_by(desc(EmailMessage.received_at))
            .limit(1)
        )
        email = result.scalar_one_or_none()

        if email:
            return {
                "has_unsubscribe": True,
                "unsubscribe_url": email.list_unsubscribe_url,
                "source": "list_unsubscribe_header",
            }

        # --- Tier 2: full body scan (on-demand, one API call) ---
        if self.user is not None:
            url = await self._scan_body_for_unsub_url(sender_id)
            if url is not None:
                return {
                    "has_unsubscribe": True,
                    "unsubscribe_url": url,
                    "source": "body_scan",
                }

        return {
            "has_unsubscribe": False,
            "unsubscribe_url": None,
            "source": None,
        }

    async def _scan_body_for_unsub_url(self, sender_id) -> str | None:
        """
        Fetch the most recent email's HTML body from Gmail and scan for
        unsubscribe links.  Returns the URL or None.
        """
        # Get the most recent non-deleted email's gmail_message_id
        result = await self.db.execute(
            select(EmailMessage.gmail_message_id)
            .where(
                EmailMessage.sender_id == sender_id,
                EmailMessage.is_deleted == False,  # noqa: E712
            )
            .order_by(desc(EmailMessage.received_at))
            .limit(1)
        )
        row = result.first()
        if not row:
            return None

        gmail_message_id = row[0]

        try:
            gmail = await asyncio.to_thread(
                GmailClient,
                self.user.access_token,
                self.user.refresh_token,
                self.user.token_expiry,
            )
            return await asyncio.to_thread(
                gmail.get_unsubscribe_url_from_body, gmail_message_id
            )
        except Exception as e:
            print(f"Warning: body scan failed for sender {sender_id}: {e}")
            return None
