from app.infrastructure.redis import redis_client


class AscentRepository:
    '''Флаг «после Хранителя игроку доступно предложение подняться».'''

    def _key(self, vk_id: int) -> str:
        return f'ascent_offer:{vk_id}'

    async def set(self, vk_id: int) -> None:
        await redis_client.set(self._key(vk_id), '1')

    async def is_pending(self, vk_id: int) -> bool:
        return bool(await redis_client.exists(self._key(vk_id)))

    async def clear(self, vk_id: int) -> None:
        await redis_client.delete(self._key(vk_id))
