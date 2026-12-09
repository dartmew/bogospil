import asyncio

from sqlalchemy import delete

from app.infrastructure.db import async_session
from app.infrastructure.models import Player
from app.infrastructure.redis import redis_client

DEV_VK_ID = 858864694


async def main():
    async with async_session() as session:
        result = await session.execute(delete(Player).where(Player.vk_id == DEV_VK_ID))
        await session.commit()
        deleted = result.rowcount

    # почистить связанное состояние в Redis (бой, событие, смерть, счётчики)
    for key in ('battle', 'busy', 'event', 'death', 'trauma_free', 'guardian_pity', 'skill_cds', 'battle_potion'):
        await redis_client.delete(f'{key}:{DEV_VK_ID}')

    if deleted:
        print(f'Игрок vk_id={DEV_VK_ID} удалён. Отправь /start, чтобы начать заново.')
    else:
        print(f'Игрока vk_id={DEV_VK_ID} не было в базе.')


asyncio.run(main())