from app.infrastructure.redis import redis_client


class GuardianRepository:
    '''Счётчик «подкидки» встречи с Хранителем (Redis).'''

    def _key(self, vk_id: int) -> str:
        return f'guardian_pity:{vk_id}'

    async def get(self, vk_id: int) -> int:
        raw = await redis_client.get(self._key(vk_id))
        return int(raw) if raw is not None else 0

    async def increment(self, vk_id: int) -> None:
        await redis_client.incr(self._key(vk_id))

    async def reset(self, vk_id: int) -> None:
        await redis_client.delete(self._key(vk_id))