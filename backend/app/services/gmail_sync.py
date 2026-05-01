"""
Gmail Sync Service — fetches emails from Gmail and stores them locally.

Sync modes (dispatched via run()):

  auto       — first run: initial sync (fetch N newest); subsequent: incremental
  load_more  — fetch older emails before oldest_synced_at
  resync     — reset state, full re-fetch (debug only)

Initial sync:
  Query Gmail with no filter; fetch up to max_results most-recent emails.
  Set last_synced_at = newest received_at, oldest_synced_at = oldest received_at.

Incremental sync:
  1. Fetch new emails:  query "after:{last_synced - 1h}", max 1000.
  2. Reconcile labels:  if last sync > 14 days ago, also re-fetch
     "after:{14_days_ago}", max 500, to pick up is_read/starred/label changes.
  3. Update last_synced_at = now.

  The ON CONFLICT upsert updates is_read/label_ids but never touches
  importance_score or user feedback — safe to run on already-scored emails.

Load more:
  Query "before:{oldest_synced + 1h}", fetch up to max_results.
  Update oldest_synced_at = min received_at of newly fetched emails.

Deduplication:
  ON CONFLICT (user_id, gmail_message_id) — idempotent, safe to re-run.
"""

import asyncio
import re
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from email.utils import parseaddr

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import EmailMessage, Sender, User
from app.services.gmail_client import GmailClient
from app.services.importance.interface import ScoringInput
from app.services.importance.gemini_scorer import GeminiScorer

_BATCH_SIZE = 50       # sub-requests per Gmail batch HTTP call (hard limit 100, 50 is safe)
_RECONCILE_DAYS = 14   # days back to re-fetch on incremental (to catch read/label changes)
_RECONCILE_MAX = 500   # max emails for reconciliation pass
_NEW_MAX = 1000        # max new emails per incremental sync

Emit = Callable[[dict], Awaitable[None]]


async def _noop_emit(_: dict) -> None:
    pass


class GmailSyncService:
    """Orchestrates syncing Gmail messages into the local database."""

    def __init__(self, db: AsyncSession, user: User):
        self.db = db
        self.user = user
        self.scorer = GeminiScorer()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def run(
        self,
        mode: str = "auto",
        max_results: int = 1000,
        progress_callback: Emit | None = None,
    ) -> dict:
        """
        Entry point for all sync operations.

        mode="auto"      → initial if last_synced_at is None, else incremental
        mode="load_more" → fetch older emails before oldest_synced_at
        mode="resync"    → reset sync state, do a fresh initial sync
        """
        async def emit(event: dict) -> None:
            if progress_callback:
                await progress_callback(event)

        gmail = await asyncio.to_thread(
            GmailClient,
            self.user.access_token,
            self.user.refresh_token,
            self.user.token_expiry,
        )
        if gmail.was_token_refreshed:
            self.user.access_token = gmail.current_access_token
            self.user.token_expiry = gmail.current_token_expiry
            self.db.add(self.user)

        if mode == "resync":
            self.user.last_synced_at = None
            self.user.oldest_synced_at = None
            self.db.add(self.user)
            return await self._initial_sync(gmail, max_results, emit)

        if mode == "load_more":
            return await self._load_more(gmail, max_results, emit)

        # mode == "auto"
        if self.user.last_synced_at is None:
            return await self._initial_sync(gmail, max_results, emit)
        return await self._incremental_sync(gmail, emit)

    # ------------------------------------------------------------------
    # Sync modes
    # ------------------------------------------------------------------

    async def _initial_sync(self, gmail: GmailClient, max_results: int, emit: Emit) -> dict:
        """
        Fetch the N most-recent emails with no date filter.
        Sets both last_synced_at (newest) and oldest_synced_at (oldest).
        """
        count, senders, max_recv, min_recv = await self._fetch_and_save(
            gmail, query="", max_results=max_results, emit=emit
        )

        now = datetime.now(timezone.utc)
        self.user.last_synced_at = max_recv or now
        self.user.oldest_synced_at = min_recv or now
        self.db.add(self.user)

        await self._finish(senders, emit)

        result = {"mode": "initial", "status": "completed",
                  "messages_synced": count, "senders_found": len(senders)}
        await emit({"phase": "done", **result})
        return result

    async def _incremental_sync(self, gmail: GmailClient, emit: Emit) -> dict:
        """
        Fetch emails newer than last_synced_at, then optionally reconcile the
        last 14 days to pick up read/label changes made directly in Gmail.
        """
        last_synced = self.user.last_synced_at
        now = datetime.now(timezone.utc)

        # Fetch new emails — go back 1 hour to cover clock drift / time zones
        after_ts = int((last_synced - timedelta(hours=1)).timestamp())
        count, senders, max_recv, _ = await self._fetch_and_save(
            gmail, query=f"after:{after_ts}", max_results=_NEW_MAX, emit=emit
        )

        # Reconcile recent emails if last sync was more than RECONCILE_DAYS ago
        # (if last sync is recent, the fetch above already covers the window)
        reconcile_cutoff = now - timedelta(days=_RECONCILE_DAYS)
        if last_synced < reconcile_cutoff:
            await emit({"phase": "reconciling"})
            rec_ts = int(reconcile_cutoff.timestamp())
            _, extra_senders, _, _ = await self._fetch_and_save(
                gmail,
                query=f"after:{rec_ts}",
                max_results=_RECONCILE_MAX,
                emit=_noop_emit,  # silent — no progress bar for reconciliation pass
            )
            senders.update(extra_senders)

        self.user.last_synced_at = max_recv or now
        self.db.add(self.user)

        await self._finish(senders, emit)

        result = {"mode": "incremental", "status": "completed",
                  "messages_synced": count, "senders_found": len(senders)}
        await emit({"phase": "done", **result})
        return result

    async def _load_more(self, gmail: GmailClient, max_results: int, emit: Emit) -> dict:
        """
        Fetch older emails before oldest_synced_at.
        Falls back to initial sync if user has never synced.
        """
        if self.user.oldest_synced_at is None:
            return await self._initial_sync(gmail, max_results, emit)

        # Add 1 hour forward buffer so we don't miss emails at the exact boundary
        before_ts = int((self.user.oldest_synced_at + timedelta(hours=1)).timestamp())
        count, senders, _, min_recv = await self._fetch_and_save(
            gmail, query=f"before:{before_ts}", max_results=max_results, emit=emit
        )

        if min_recv and (self.user.oldest_synced_at is None or min_recv < self.user.oldest_synced_at):
            self.user.oldest_synced_at = min_recv
            self.db.add(self.user)

        await self._finish(senders, emit)

        result = {"mode": "load_more", "status": "completed",
                  "messages_synced": count, "senders_found": len(senders)}
        await emit({"phase": "done", **result})
        return result

    # ------------------------------------------------------------------
    # Core: fetch IDs → fetch metadata → upsert DB
    # ------------------------------------------------------------------

    async def _fetch_and_save(
        self,
        gmail: GmailClient,
        query: str,
        max_results: int,
        emit: Emit,
    ) -> tuple[int, set[str], datetime | None, datetime | None]:
        """
        Fetch message IDs matching query, download metadata, upsert to DB.

        The ON CONFLICT upsert updates mutable fields (is_read, label_ids, snippet,
        subject, has_list_unsubscribe) but never touches importance_score,
        importance_signals, or is_deleted — safe for reconciliation passes.

        Returns:
            (synced_count, senders_seen, max_received_at, min_received_at)
        """
        await emit({"phase": "fetching_ids"})
        message_ids = await self._fetch_message_ids(gmail, query=query, max_results=max_results)
        total = len(message_ids)
        print(f"[sync] query={query!r} → {total} IDs")

        if not message_ids:
            return 0, set(), None, None

        await emit({"phase": "fetching", "done": 0, "total": total})
        all_metadata = await self._fetch_all_metadata(gmail, message_ids, emit)

        await emit({"phase": "saving", "done": 0, "total": len(all_metadata)})

        synced_count = 0
        senders_seen: set[str] = set()
        max_recv: datetime | None = None
        min_recv: datetime | None = None

        for i, msg_data in enumerate(all_metadata, 1):
            sender_id, received_at = await self._process_message(msg_data)
            if sender_id:
                senders_seen.add(str(sender_id))
                synced_count += 1
                if received_at:
                    if max_recv is None or received_at > max_recv:
                        max_recv = received_at
                    if min_recv is None or received_at < min_recv:
                        min_recv = received_at
            if i % 50 == 0 or i == len(all_metadata):
                await emit({"phase": "saving", "done": i, "total": len(all_metadata)})

        return synced_count, senders_seen, max_recv, min_recv

    async def _finish(self, senders_seen: set[str], emit: Emit) -> None:
        """Score unscored emails, refresh sender stats, flush DB."""
        await emit({"phase": "scoring"})
        await self._score_unscored_messages(emit)

        await emit({"phase": "finishing"})
        if senders_seen:
            await self._refresh_all_sender_stats(senders_seen)
            await self._resolve_all_display_names(senders_seen)

        await self.db.flush()

    # ------------------------------------------------------------------
    # Gmail API helpers
    # ------------------------------------------------------------------

    async def _fetch_message_ids(
        self, gmail: GmailClient, query: str = "", max_results: int | None = None
    ) -> list[str]:
        """Paginate through messages.list to collect up to max_results IDs."""
        all_ids: list[str] = []
        page_token = None
        remaining = max_results if max_results is not None else settings.gmail_sync_max_results

        while remaining > 0:
            batch_size = min(remaining, 500)
            result = await asyncio.to_thread(
                gmail.list_messages,
                query=query,
                max_results=batch_size,
                page_token=page_token,
            )
            messages = result.get("messages", [])
            if not messages:
                break

            all_ids.extend(msg["id"] for msg in messages)
            remaining -= len(messages)
            page_token = result.get("nextPageToken")
            if not page_token:
                break

        return all_ids

    async def _fetch_all_metadata(
        self,
        gmail: GmailClient,
        message_ids: list[str],
        emit: Emit,
    ) -> list[dict]:
        """
        Fetch metadata for all messages using Gmail Batch API.

        Chunks into groups of _BATCH_SIZE (50) and issues one HTTP call per chunk.
        Sequential to avoid thread-safety issues with the Google client library.
        """
        total = len(message_ids)
        done_count = 0
        all_results: list[dict] = []

        chunks = [message_ids[i: i + _BATCH_SIZE] for i in range(0, total, _BATCH_SIZE)]

        for chunk in chunks:
            try:
                data = await asyncio.to_thread(gmail.get_batch_metadata, chunk)
                all_results.extend(data)
            except Exception as e:
                print(f"Warning: batch fetch failed: {e}")
            done_count += len(chunk)
            await emit({"phase": "fetching", "done": done_count, "total": total})

        return all_results

    # ------------------------------------------------------------------
    # DB write helpers
    # ------------------------------------------------------------------

    async def _process_message(
        self, msg_data: dict
    ) -> tuple[str | None, datetime | None]:
        """
        Upsert one email message into the DB.

        On conflict (already exists): updates is_read, label_ids, snippet, subject,
        has_list_unsubscribe — but NOT importance_score, importance_signals, or
        is_deleted (user feedback is preserved).

        Returns (sender_id, received_at) or (None, None) on bad data.
        """
        headers = {
            h["name"].lower(): h["value"]
            for h in msg_data.get("payload", {}).get("headers", [])
        }

        from_raw = headers.get("from", "")
        display_name, email_addr = parseaddr(from_raw)
        email_addr = email_addr.lower().strip()
        if not email_addr:
            return None, None

        sender = await self._get_or_create_sender(email_addr, display_name)

        snippet = msg_data.get("snippet", "")
        has_unsub, unsub_url = self._extract_list_unsubscribe(
            headers.get("list-unsubscribe", ""), snippet=snippet
        )

        label_ids = msg_data.get("labelIds", [])
        is_read = "UNREAD" not in label_ids
        internal_date_ms = int(msg_data.get("internalDate", "0"))
        received_at = datetime.fromtimestamp(internal_date_ms / 1000, tz=timezone.utc)

        stmt = pg_insert(EmailMessage).values(
            user_id=self.user.id,
            sender_id=sender.id,
            gmail_message_id=msg_data["id"],
            thread_id=msg_data.get("threadId"),
            subject=headers.get("subject"),
            snippet=snippet,
            sender_raw=from_raw,
            is_read=is_read,
            label_ids=label_ids,
            has_list_unsubscribe=has_unsub,
            list_unsubscribe_url=unsub_url,
            received_at=received_at,
        )
        stmt = stmt.on_conflict_do_update(
            constraint="uq_email_user_gmail_id",
            set_={
                "is_read": is_read,
                "label_ids": label_ids,
                "snippet": snippet,
                "subject": headers.get("subject"),
                "has_list_unsubscribe": has_unsub,
                "list_unsubscribe_url": unsub_url,
                # NOTE: importance_score, importance_signals, is_deleted intentionally excluded
            },
        )
        await self.db.execute(stmt)
        return sender.id, received_at

    async def _get_or_create_sender(self, email_address: str, display_name: str) -> Sender:
        stmt = (
            pg_insert(Sender)
            .values(
                user_id=self.user.id,
                email_address=email_address,
                display_name=display_name if display_name else None,
            )
            .on_conflict_do_nothing(constraint="uq_sender_user_email")
        )
        await self.db.execute(stmt)
        result = await self.db.execute(
            select(Sender).where(
                Sender.user_id == self.user.id,
                Sender.email_address == email_address,
            )
        )
        return result.scalar_one()

    # ------------------------------------------------------------------
    # Importance scoring
    # ------------------------------------------------------------------

    async def _score_unscored_messages(self, emit: Emit | None = None):
        """
        Score all messages with importance_score = NULL (newly inserted emails).
        Existing scored emails are skipped — user feedback is preserved.
        """
        result = await self.db.execute(
            select(EmailMessage).where(
                EmailMessage.user_id == self.user.id,
                EmailMessage.importance_score.is_(None),
                EmailMessage.is_deleted == False,  # noqa: E712
            )
        )
        messages = result.scalars().all()
        if not messages:
            return

        inputs = [
            ScoringInput(
                sender_email=msg.sender_raw,
                subject=msg.subject,
                snippet=msg.snippet,
                label_ids=msg.label_ids or [],
                is_read=msg.is_read,
            )
            for msg in messages
        ]

        total = len(messages)
        done = 0

        # Wire up a progress queue if the scorer supports it and we have an emitter
        progress_q: asyncio.Queue[int] | None = None
        if emit is not None and hasattr(self.scorer, "score_batch"):
            progress_q = asyncio.Queue()

            async def _emit_progress() -> None:
                nonlocal done
                while done < total:
                    await progress_q.get()
                    done += 1
                    await emit({"phase": "scoring", "done": done, "total": total})

            progress_task = asyncio.create_task(_emit_progress())

        if progress_q is not None:
            results = await self.scorer.score_batch(inputs, on_progress=progress_q)
            await progress_task
        else:
            results = await self.scorer.score_batch(inputs)

        for msg, res in zip(messages, results):
            msg.importance_score = res.importance_score
            msg.importance_signals = {"signals": res.signals, "reason": res.reason}
            self.db.add(msg)

    # ------------------------------------------------------------------
    # Sender stats (batched)
    # ------------------------------------------------------------------

    async def _refresh_all_sender_stats(self, sender_ids: set[str]) -> None:
        stats_q = (
            select(
                EmailMessage.sender_id,
                func.count()
                .filter(EmailMessage.is_read == False, EmailMessage.is_deleted == False)  # noqa: E712
                .label("unread_count"),
                func.count()
                .filter(EmailMessage.is_deleted == False)  # noqa: E712
                .label("total_count"),
                func.coalesce(
                    func.max(EmailMessage.importance_score).filter(EmailMessage.is_deleted == False),  # noqa: E712
                    0.0,
                ).label("max_imp"),
                func.max(EmailMessage.received_at)
                .filter(EmailMessage.is_deleted == False)  # noqa: E712
                .label("last_at"),
            )
            .where(EmailMessage.sender_id.in_(list(sender_ids)))
            .group_by(EmailMessage.sender_id)
        )
        rows = (await self.db.execute(stats_q)).all()

        for row in rows:
            await self.db.execute(
                update(Sender)
                .where(Sender.id == row.sender_id)
                .values(
                    unread_count=row.unread_count,
                    total_count=row.total_count,
                    max_importance_score=row.max_imp,
                    last_email_at=row.last_at,
                )
            )

    async def _resolve_all_display_names(self, sender_ids: set[str]) -> None:
        sub = (
            select(
                EmailMessage.sender_id,
                EmailMessage.sender_raw,
                func.row_number()
                .over(
                    partition_by=EmailMessage.sender_id,
                    order_by=func.count().desc(),
                )
                .label("rn"),
            )
            .where(EmailMessage.sender_id.in_(list(sender_ids)))
            .group_by(EmailMessage.sender_id, EmailMessage.sender_raw)
            .subquery()
        )
        rows = (
            await self.db.execute(
                select(sub.c.sender_id, sub.c.sender_raw).where(sub.c.rn == 1)
            )
        ).all()

        for row in rows:
            name, _ = parseaddr(row.sender_raw)
            name = name.strip() if name else None
            if name:
                await self.db.execute(
                    update(Sender).where(Sender.id == row.sender_id).values(display_name=name)
                )

    # ------------------------------------------------------------------
    # Unsubscribe detection
    # ------------------------------------------------------------------

    def _extract_list_unsubscribe(
        self, header_value: str, snippet: str = ""
    ) -> tuple[bool, str | None]:
        if header_value:
            urls = re.findall(r"<(https?://[^>]+)>", header_value)
            if urls:
                return True, urls[0]
            if "mailto:" in header_value:
                return True, None

        if snippet:
            lower = snippet.lower()
            if any(kw in lower for kw in ("unsubscribe", "opt out", "opt-out", "退订", "取消订阅")):
                return True, None

        return False, None
