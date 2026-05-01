"""
Alembic environment configuration for async PostgreSQL.

This file tells Alembic how to connect to the database and where to find
the SQLAlchemy models. It uses the async engine from our app config.
"""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

# Import our app's settings and models
from app.config import settings
from app.db.base import Base

# Import all models so Alembic knows about them for autogenerate.
# Even though we write migrations by hand, this import ensures
# Base.metadata has all tables registered.
from app.models import User, Sender, EmailMessage  # noqa: F401

# --- Alembic Config ---
config = context.config

# Set up Python logging from alembic.ini
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# This is what Alembic compares against when generating migrations
target_metadata = Base.metadata


def run_migrations_offline():
    """
    Run migrations in 'offline' mode — generates SQL without connecting to DB.
    Useful for reviewing migration SQL before applying.
    """
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    """Helper: configure Alembic context with a live connection and run."""
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online():
    """
    Run migrations in 'online' mode — connects to the real database.
    Uses our async engine from app.config.
    """
    connectable = create_async_engine(settings.database_url)

    async with connectable.connect() as connection:
        # run_sync bridges async connection to Alembic's sync API
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


# --- Entry Point ---
if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
