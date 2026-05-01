"""
Undo Token Store — temporary storage for reversible bulk actions.

When a user performs a bulk action (mark-all-read, delete-all), we:
1. Generate a random undo token
2. Store the action details in Redis with a 30-second TTL
3. Return the token to the frontend

The frontend shows a snackbar with an "Undo" button and a countdown.
If the user clicks Undo within 30 seconds, we read the token from Redis
and reverse the action. After 30 seconds, Redis auto-deletes the token.

Data structure stored in Redis:
{
    "action": "mark_read" | "delete_all",
    "email_ids": ["uuid1", "uuid2", ...],      # Local DB IDs
    "gmail_ids": ["gmail_id1", "gmail_id2", ...], # Gmail message IDs
    "sender_id": "uuid"
}
"""

import json
import secrets

from app.cache.redis_client import redis_pool

# How long undo tokens remain valid (in seconds)
UNDO_TTL_SECONDS = 30


async def store_undo_token(data: dict) -> str:
    """
    Store undo data in Redis and return the token.

    Args:
        data: dict with action type, email IDs, and sender ID

    Returns:
        A random URL-safe token string
    """
    token = secrets.token_urlsafe(16)
    key = f"undo:{token}"
    await redis_pool.client.setex(key, UNDO_TTL_SECONDS, json.dumps(data))
    return token


async def get_and_delete_undo_token(token: str) -> dict | None:
    """
    Retrieve and delete an undo token (one-time use).

    Returns:
        The undo data dict, or None if the token has expired or was already used
    """
    key = f"undo:{token}"
    # GET then DELETE — the token is consumed on first use
    raw = await redis_pool.client.get(key)
    if raw:
        await redis_pool.client.delete(key)
        return json.loads(raw)
    return None
