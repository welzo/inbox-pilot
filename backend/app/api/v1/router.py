"""
API v1 Router — mounts all endpoint modules under /api/v1.

Endpoint groups:
  /api/v1/auth/      → Google OAuth login/callback/logout
  /api/v1/sync/      → Gmail sync triggers
  /api/v1/senders/   → Sender list, bulk actions, unsubscribe
  /api/v1/emails/    → Email listing (sender detail, important emails)
"""

from fastapi import APIRouter

from app.api.v1 import auth, emails, senders, sync

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(sync.router, prefix="/sync", tags=["sync"])
api_router.include_router(senders.router, prefix="/senders", tags=["senders"])
api_router.include_router(emails.router, prefix="/emails", tags=["emails"])
