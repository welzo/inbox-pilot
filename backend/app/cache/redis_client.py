"""
Redis Connection Pool — singleton for the entire application.

We use Redis only for temporary undo tokens (30-second TTL).
No persistent data is stored in Redis.

The pool is initialized on app startup and closed on shutdown
(see app/main.py lifespan handler).
"""

import redis.asyncio as redis

from app.config import settings


class RedisPool:
    """
    Manages a Redis connection pool.

    Usage:
        pool = RedisPool()
        await pool.initialize()      # Call once on startup
        client = pool.client         # Use this to get/set keys
        await pool.close()           # Call once on shutdown
    """

    def __init__(self):
        self._pool: redis.Redis | None = None

    async def initialize(self):
        """Create the Redis connection. Called once on app startup."""
        self._pool = redis.from_url(
            settings.redis_url,
            decode_responses=True,  # Return strings instead of bytes
        )

    async def close(self):
        """Close the Redis connection. Called once on app shutdown."""
        if self._pool:
            await self._pool.close()

    @property
    def client(self) -> redis.Redis:
        """
        Get the Redis client instance.
        Raises RuntimeError if called before initialize().
        """
        if not self._pool:
            raise RuntimeError(
                "Redis pool not initialized. "
                "Make sure the app lifespan handler ran."
            )
        return self._pool


# Singleton instance — import this in other modules
redis_pool = RedisPool()
