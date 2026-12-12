import asyncio

import pytest
from sqlalchemy import text

from app.infrastructure.db import async_session, engine
from app.infrastructure.redis import redis_client


@pytest.fixture(scope='session')
def db_ready():
    '''Пропустить тест, если PostgreSQL недоступен.'''
    async def check():
        try:
            async with async_session() as session:
                await session.execute(text('SELECT 1'))
            return True
        except Exception:
            return False
        finally:
            try:
                await engine.dispose()
            except Exception:
                pass

    if not asyncio.run(check()):
        pytest.skip('PostgreSQL недоступен — подними docker compose up -d')


@pytest.fixture(scope='session')
def redis_ready():
    '''Пропустить тест, если Redis недоступен.'''
    async def check():
        try:
            ok = bool(await redis_client.ping())
            return ok
        except Exception:
            return False
        finally:
            try:
                await redis_client.connection_pool.disconnect()
            except Exception:
                pass

    if not asyncio.run(check()):
        pytest.skip('Redis недоступен — подними docker compose up -d')
