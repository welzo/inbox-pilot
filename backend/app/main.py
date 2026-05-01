"""
FastAPI application entry point.

This file:
1. Creates the FastAPI app with a lifespan handler (startup/shutdown)
2. Configures CORS so the React frontend can make API calls
3. Mounts the API router under /api/v1

Run with:
    uvicorn app.main:app --reload
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.cache.redis_client import redis_pool
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Runs on application startup and shutdown.

    Startup:  initialize the Redis connection pool
    Shutdown: close the Redis connection pool cleanly
    """
    await redis_pool.initialize()
    yield
    await redis_pool.close()


# --- Create the FastAPI app ---
app = FastAPI(
    title="Inbox Pilot",
    description="AI-assisted Gmail cleanup — organized by sender",
    version="0.1.0",
    lifespan=lifespan,
)

# --- CORS Middleware ---
# This allows the React frontend (on a different port) to call the API.
# In development with Vite proxy, CORS isn't strictly needed, but we
# include it for robustness and for non-proxy setups.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],   # Only allow our frontend
    allow_credentials=True,                  # Allow cookies to be sent
    allow_methods=["*"],                     # Allow all HTTP methods
    allow_headers=["*"],                     # Allow all headers
)

# --- Mount API Routes ---
# All endpoints live under /api/v1/
app.include_router(api_router, prefix="/api/v1")
