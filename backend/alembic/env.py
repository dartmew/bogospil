import asyncio
import os
import sys
from pathlib import Path
from urllib.parse import quote_plus
from logging.config import fileConfig

from dotenv import load_dotenv
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context

# .env в корне проекта (backend/alembic/env.py → ../../.env), он в .gitignore
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.infrastructure.db import Base
from app.infrastructure import models  # noqa: F401 — импорт ради регистрации таблиц

config = context.config

# URL собираем из окружения; в контейнере хост/порт БД приходят из compose.
DB_HOST = os.getenv('POSTGRES_HOST', 'localhost')
DB_PORT = os.getenv('POSTGRES_PORT', '5433')
DB_URL = (
    f"postgresql+asyncpg://{os.getenv('POSTGRES_USER', 'bogospil')}:"
    f"{quote_plus(os.getenv('POSTGRES_PASSWORD', ''))}@{DB_HOST}:{DB_PORT}/"
    f"{os.getenv('POSTGRES_DB', 'bogospil')}"
)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=DB_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = create_async_engine(DB_URL, poolclass=pool.NullPool)
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()