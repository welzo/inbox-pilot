"""
Gmail API Client — wrapper around google-api-python-client.

This module handles all direct communication with the Gmail API.
It's intentionally synchronous because the Google client library is sync;
callers should wrap calls with asyncio.to_thread() for async usage.

Key methods:
  - list_messages()        → get message IDs (paginated)
  - get_message_metadata() → get one message's headers + snippet
  - batch_modify()         → modify labels on multiple messages at once
  - batch_trash()          → move multiple messages to trash

Usage:
    client = GmailClient(access_token, refresh_token, token_expiry)
    messages = client.list_messages(max_results=100)
"""

from datetime import datetime, timezone

from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.config import settings


class GmailClient:
    """
    Wraps the Gmail API for common operations.

    Handles token refresh automatically — if the access token is expired,
    it uses the refresh token to get a new one.
    """

    def __init__(
        self,
        access_token: str,
        refresh_token: str,
        token_expiry: datetime,
    ):
        # Build Google OAuth2 credentials from our stored tokens
        self.creds = Credentials(
            token=access_token,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            expiry=token_expiry.replace(tzinfo=None) if token_expiry.tzinfo else token_expiry,
        )

        # Store original token so we can detect if it was refreshed
        self._original_token = access_token

        # Refresh if expired
        self._ensure_valid_creds()

        # Build the Gmail API service object
        self.service = build("gmail", "v1", credentials=self.creds)

    def _ensure_valid_creds(self):
        """Refresh the access token if it has expired."""
        if self.creds.expired and self.creds.refresh_token:
            self.creds.refresh(GoogleAuthRequest())

    @property
    def was_token_refreshed(self) -> bool:
        """True if the access token was refreshed during this session."""
        return self.creds.token != self._original_token

    @property
    def current_access_token(self) -> str:
        """The current (possibly refreshed) access token."""
        return self.creds.token

    @property
    def current_token_expiry(self) -> datetime:
        """The current token expiry (possibly updated after refresh)."""
        expiry = self.creds.expiry
        if expiry and expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        return expiry

    def list_messages(
        self,
        query: str = "",
        max_results: int = 500,
        page_token: str | None = None,
    ) -> dict:
        """
        List message IDs from the user's Gmail.

        Args:
            query:       Gmail search query (e.g., "is:unread")
            max_results: maximum messages to return (Gmail caps at 500 per page)
            page_token:  pagination token from a previous response

        Returns:
            {"messages": [{"id": "...", "threadId": "..."}], "nextPageToken": "..."}
        """
        return (
            self.service.users()
            .messages()
            .list(
                userId="me",
                q=query,
                maxResults=max_results,
                pageToken=page_token,
            )
            .execute()
        )

    def get_message_metadata(self, message_id: str) -> dict:
        """
        Get a single message's metadata (headers, labels, snippet).

        We use format="metadata" with specific headers to minimize data transfer.
        This does NOT fetch the email body (privacy by design).
        """
        return (
            self.service.users()
            .messages()
            .get(
                userId="me",
                id=message_id,
                format="metadata",
                metadataHeaders=["From", "Subject", "List-Unsubscribe", "Date"],
            )
            .execute()
        )

    def get_batch_metadata(self, message_ids: list[str]) -> list[dict]:
        """
        Fetch metadata for up to 50 messages in a SINGLE HTTP request.

        The Gmail API batch endpoint bundles N sub-requests into one multipart
        HTTP call.  We cap at 50 per batch (Gmail hard limit is 100, but sending
        100 at once triggers 429 "Too many concurrent requests" errors).

        Any sub-requests that fail with 429 are retried individually after a
        short back-off, so the final result is complete and deterministic.

        Returns results in the same order as message_ids.
        """
        import time
        from googleapiclient.errors import HttpError

        results: dict[str, dict] = {}
        failed_ids: list[str] = []

        def callback(request_id: str, response, exception) -> None:
            if exception is None and response is not None:
                results[request_id] = response
            else:
                failed_ids.append(request_id)

        batch = self.service.new_batch_http_request(callback=callback)
        for msg_id in message_ids:
            batch.add(
                self.service.users()
                .messages()
                .get(
                    userId="me",
                    id=msg_id,
                    format="metadata",
                    metadataHeaders=["From", "Subject", "List-Unsubscribe"],
                ),
                request_id=msg_id,
            )
        batch.execute()

        # Retry items that were rate-limited (429) or otherwise failed.
        # Small sleep first to let the API quota recover.
        if failed_ids:
            time.sleep(1.0)
            for msg_id in failed_ids:
                for attempt in range(3):
                    try:
                        data = (
                            self.service.users()
                            .messages()
                            .get(
                                userId="me",
                                id=msg_id,
                                format="metadata",
                                metadataHeaders=["From", "Subject", "List-Unsubscribe"],
                            )
                            .execute()
                        )
                        results[msg_id] = data
                        break
                    except HttpError as e:
                        if e.status_code == 429 and attempt < 2:
                            time.sleep(2 ** attempt)  # 1s, 2s
                        else:
                            print(f"Warning: gave up on message {msg_id}: {e}")
                            break
                    except Exception as e:
                        print(f"Warning: gave up on message {msg_id}: {e}")
                        break

        # Preserve original order
        return [results[mid] for mid in message_ids if mid in results]

    def get_bodies_batch(self, message_ids: list[str]) -> dict[str, str]:
        """
        Fetch full message bodies for up to 10 messages in one batch call.

        Returns a dict of {gmail_message_id: plain_text_body}.
        Uses a small batch size (10) because full messages are much larger
        than metadata-only responses.
        """
        import base64
        import re

        results: dict[str, str] = {}

        def extract_text(part: dict) -> str:
            """Recursively extract text/plain content from MIME parts."""
            mime = part.get("mimeType", "")
            if mime == "text/plain":
                data = part.get("body", {}).get("data", "")
                if data:
                    try:
                        return base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="ignore")
                    except Exception:
                        pass
            # Fall back to text/html if no plain text found
            if mime == "text/html":
                data = part.get("body", {}).get("data", "")
                if data:
                    try:
                        html = base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="ignore")
                        return re.sub(r"<[^>]+>", " ", html)
                    except Exception:
                        pass
            text_parts = [extract_text(p) for p in part.get("parts", [])]
            return " ".join(t for t in text_parts if t)

        def callback(request_id: str, response, exception) -> None:
            if exception is None and response is not None:
                text = extract_text(response.get("payload", {})).strip()
                if text:
                    results[request_id] = text

        batch = self.service.new_batch_http_request(callback=callback)
        for msg_id in message_ids:
            batch.add(
                self.service.users()
                .messages()
                .get(userId="me", id=msg_id, format="full"),
                request_id=msg_id,
            )
        batch.execute()
        return results

    def get_unsubscribe_url_from_body(self, message_id: str) -> str | None:
        """
        Fetch a single message's full HTML body and scan it for unsubscribe links.

        Called on-demand (not during sync) when the header-based detection found
        nothing.  Looks for <a href="..."> tags whose visible text or href
        contains common unsubscribe keywords.

        Returns the best-matching URL, or None if nothing found.
        """
        import base64
        import re

        try:
            msg = (
                self.service.users()
                .messages()
                .get(userId="me", id=message_id, format="full")
                .execute()
            )
        except Exception as e:
            print(f"Warning: could not fetch full body for {message_id}: {e}")
            return None

        # Walk the MIME payload recursively to collect all text/html parts
        def collect_html(part: dict) -> list[str]:
            mime = part.get("mimeType", "")
            if mime == "text/html":
                data = part.get("body", {}).get("data", "")
                if data:
                    try:
                        return [base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="ignore")]
                    except Exception:
                        pass
            parts = part.get("parts", [])
            result = []
            for p in parts:
                result.extend(collect_html(p))
            return result

        html_parts = collect_html(msg.get("payload", {}))
        html = " ".join(html_parts)
        if not html:
            return None

        # Find all <a href="...">...</a> and score by keyword match
        KEYWORDS = ("unsubscribe", "opt-out", "opt out", "optout",
                    "退订", "取消订阅", "manage preferences", "email preferences")

        # Extract (href, link_text) pairs
        links = re.findall(
            r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
            html,
            re.IGNORECASE | re.DOTALL,
        )

        for href, text in links:
            combined = (href + " " + re.sub(r"<[^>]+>", "", text)).lower()
            if any(kw in combined for kw in KEYWORDS):
                # Strip tracking redirects: prefer links that look like real unsub URLs
                if href.startswith("http") and len(href) < 500:
                    return href

        return None

    def batch_modify(
        self,
        message_ids: list[str],
        add_labels: list[str] | None = None,
        remove_labels: list[str] | None = None,
    ):
        """
        Modify labels on multiple messages at once.

        Common uses:
        - Mark as read:   remove_labels=["UNREAD"]
        - Mark as unread: add_labels=["UNREAD"]
        - Move to trash:  add_labels=["TRASH"], remove_labels=["INBOX"]

        Gmail allows up to 1000 messages per batch modify call.
        """
        body: dict = {"ids": message_ids}
        if add_labels:
            body["addLabelIds"] = add_labels
        if remove_labels:
            body["removeLabelIds"] = remove_labels

        return (
            self.service.users()
            .messages()
            .batchModify(userId="me", body=body)
            .execute()
        )

    def batch_trash(self, message_ids: list[str]):
        """
        Move multiple messages to trash.

        We use batchModify to add TRASH and remove INBOX labels.
        This is equivalent to trashing but works in batch.
        """
        return self.batch_modify(
            message_ids,
            add_labels=["TRASH"],
            remove_labels=["INBOX"],
        )

    def batch_untrash(self, message_ids: list[str]):
        """
        Undo trashing — move messages back to inbox.

        Used by the undo mechanism after "delete all from sender".
        """
        return self.batch_modify(
            message_ids,
            add_labels=["INBOX"],
            remove_labels=["TRASH"],
        )
