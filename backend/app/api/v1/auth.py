"""
Authentication Endpoints — Google OAuth2 flow.

The OAuth2 flow works like this:

  1. User clicks "Sign in with Google" → frontend navigates to /api/v1/auth/login
  2. Backend builds Google OAuth URL and redirects the browser there
  3. User consents on Google's page
  4. Google redirects to /api/v1/auth/callback with an authorization code
  5. Backend exchanges the code for tokens (access_token + refresh_token)
  6. Backend fetches user info from Google's userinfo endpoint
  7. Backend creates/updates the user in PostgreSQL
  8. Backend creates a JWT session token and sets it as an httpOnly cookie
  9. Backend redirects to the frontend (/)

Security measures:
  - CSRF protection via a random "state" parameter stored in a short-lived cookie
  - Session cookie is httpOnly (not accessible by JavaScript)
  - access_type=offline ensures we get a refresh_token for long-lived API access
  - prompt=consent forces the consent screen (guarantees refresh_token)
"""

import secrets
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from jose import jwt
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.config import settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.user import UserResponse

router = APIRouter()

# --- Google OAuth2 URLs ---
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"

# Scopes we request:
#   openid + email + profile: basic user info
#   gmail.modify: read emails + modify labels (mark read, trash)
SCOPES = "openid email profile https://www.googleapis.com/auth/gmail.modify"


@router.get("/login")
async def login():
    """
    Step 1: Redirect the user to Google's OAuth consent screen.

    The browser navigates here when the user clicks "Sign in with Google".
    We generate a random state token for CSRF protection and redirect.
    """
    # Generate CSRF state token
    state = secrets.token_urlsafe(32)

    # Build the Google OAuth URL with all required parameters
    params = (
        f"client_id={settings.google_client_id}"
        f"&redirect_uri={settings.google_redirect_uri}"
        f"&response_type=code"
        f"&scope={SCOPES}"
        f"&access_type=offline"   # Get a refresh_token
        f"&prompt=consent"        # Always show consent (ensures refresh_token)
        f"&state={state}"
    )

    response = RedirectResponse(url=f"{GOOGLE_AUTH_URL}?{params}")

    # Store the state in a short-lived cookie for verification in the callback
    response.set_cookie(
        "oauth_state",
        state,
        httponly=True,
        max_age=600,         # 10 minutes — enough time to complete consent
        samesite="lax",
    )

    return response


@router.get("/callback")
async def callback(
    code: str,
    state: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Step 2: Handle Google's redirect after user consents.

    Google sends us an authorization code, which we exchange for:
    - access_token (short-lived, ~1 hour)
    - refresh_token (long-lived, used to get new access tokens)
    - id_token (contains user info)
    """
    # --- Verify CSRF state ---
    stored_state = request.cookies.get("oauth_state")
    if not stored_state or stored_state != state:
        raise HTTPException(status_code=400, detail="Invalid OAuth state (CSRF check failed)")

    # --- Exchange authorization code for tokens ---
    async with httpx.AsyncClient() as client:
        token_response = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if token_response.status_code != 200:
            raise HTTPException(
                status_code=400,
                detail=f"Token exchange failed: {token_response.text}",
            )
        tokens = token_response.json()

        # --- Fetch user info from Google ---
        userinfo_response = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        if userinfo_response.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to fetch user info")
        userinfo = userinfo_response.json()

    # --- Calculate when the access token expires ---
    token_expiry = datetime.now(timezone.utc) + timedelta(
        seconds=tokens.get("expires_in", 3600)
    )

    # --- Create or update the user in our database ---
    # Uses PostgreSQL's INSERT ... ON CONFLICT (upsert)
    stmt = (
        pg_insert(User)
        .values(
            google_id=userinfo["sub"],          # Google's stable user ID
            email=userinfo["email"],
            display_name=userinfo.get("name"),
            access_token=tokens["access_token"],
            refresh_token=tokens.get("refresh_token", ""),
            token_expiry=token_expiry,
        )
        .on_conflict_do_update(
            index_elements=["google_id"],
            set_={
                "access_token": tokens["access_token"],
                # Only update refresh_token if Google provided a new one
                # (Google only sends it on first auth or when prompt=consent)
                "refresh_token": tokens.get("refresh_token")
                or User.refresh_token,
                "token_expiry": token_expiry,
                "display_name": userinfo.get("name"),
                "email": userinfo["email"],
            },
        )
        .returning(User.id)
    )
    result = await db.execute(stmt)
    user_id = result.scalar_one()
    await db.commit()

    # --- Create a JWT session token ---
    session_token = jwt.encode(
        {
            "sub": str(user_id),
            "exp": datetime.now(timezone.utc)
            + timedelta(minutes=settings.jwt_expire_minutes),
        },
        settings.secret_key,
        algorithm=settings.jwt_algorithm,
    )

    # --- Set the session cookie and redirect to frontend ---
    response = RedirectResponse(url=f"{settings.frontend_url}/?auth=success")

    response.set_cookie(
        "session",
        session_token,
        httponly=True,          # Not accessible by JavaScript (XSS protection)
        samesite="lax",         # Sent on same-site navigations
        max_age=settings.jwt_expire_minutes * 60,
        secure=False,           # Set True in production (requires HTTPS)
    )

    # Clean up the OAuth state cookie
    response.delete_cookie("oauth_state")

    return response


@router.get("/me", response_model=UserResponse)
async def me(current_user: User = Depends(get_current_user)):
    """Return the currently authenticated user's info."""
    return current_user


@router.post("/logout", status_code=204)
async def logout(response: Response):
    """Clear the session cookie, effectively logging the user out."""
    response.delete_cookie("session")


@router.post("/body-access-consent", response_model=UserResponse)
async def grant_body_access(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Grant consent for full email body access.

    Once granted, subsequent syncs will fetch email bodies for deeper
    importance scoring.  The user can see (and revoke) this in settings.
    """
    current_user.body_access_granted = True
    db.add(current_user)
    await db.flush()
    return current_user
