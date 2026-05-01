"""
Database session management.

Provides:
- engine: the async connection pool to PostgreSQL
- AsyncSessionLocal: factory for creating new sessions
- get_db(): FastAPI dependency that gives each request its own DB session
"""

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import settings

# --- Connection Pool ---
# create_async_engine manages a pool of database connections.
# pool_size=10 means up to 10 persistent connections; max_overflow=20
# allows up to 20 additional connections under heavy load.
engine = create_async_engine(
    settings.database_url,
    echo=False,       # Set True to log all SQL queries (noisy but useful for debugging)
    pool_size=10,
    max_overflow=20,
)

# --- Session Factory ---
# async_sessionmaker creates new AsyncSession instances.
# expire_on_commit=False prevents SQLAlchemy from trying to lazy-load
# attributes after commit (which would fail in async context).
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db():
    """
    FastAPI dependency that provides a database session for each request.

    Usage in an endpoint:
        async def my_endpoint(db: AsyncSession = Depends(get_db)):
            ...

    The session auto-commits on success or rolls back on exception.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
