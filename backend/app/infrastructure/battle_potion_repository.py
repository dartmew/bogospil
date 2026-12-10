from app.infrastructure.redis import redis_client


class BattlePotionRepository:
    '''Флаг «одно зелье за ход» (Redis).'''

    def _key(self, vk_id: int) -> str:
        return f'battle_potion:{vk_id}'

    async def is_used(self, vk_id: int) -> bool:
        return await redis_client.get(self._key(vk_id)) is not None

    async def mark_used(self, vk_id: int) -> None:
        await redis_client.set(self._key(vk_id), '1')

    async def clear(self, vk_id: int) -> None:
        await redis_client.delete(self._key(vk_id))