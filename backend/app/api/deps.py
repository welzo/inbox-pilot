"""
FastAPI Dependencies — shared across all API endpoints.

The main dependency here is get_current_user(), which extracts the JWT
session token from the httpOnly cookie, validates it, and returns the
User model instance.

How auth works in this app:
1. User logs in via Google OAuth → backend sets a JWT in a httpOnly cookie
2. Every subsequent request includes the cookie automatically
3. This dependency reads the cookie, decodes the JWT, and fetches the user
4. If the cookie is missing or invalid → 401 Unauthorized
"""

from fastapi import Depends, HTTPException, Request, status
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.session import get_db
from app.models.user import User


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    FastAPI dependency: extract and validate the session cookie.

    Returns the authenticated User, or raises 401 if not authenticated.
    """
    # Read the JWT from the httpOnly cookie named "session"
    token = request.cookies.get("session")
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated — no session cookie found",
        )

    # Decode and validate the JWT
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        user_id: str = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid session token — missing user ID",
            )
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token",
        )

    # Fetch the user from the database
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found — may have been deleted",
        )

    return user
