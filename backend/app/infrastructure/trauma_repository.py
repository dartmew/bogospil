from app.infrastructure.redis import redis_client

FREE_TRAUMA_TTL = 12 * 60 * 60  # 12 часов


class TraumaRepository:
    '''Кулдаун бесплатного снятия травм (раз в 12 часов).'''

    def _key(self, vk_id: int) -> str:
        return f'trauma_free:{vk_id}'

    async def is_free_available(self, vk_id: int) -> bool:
        return not bool(await redis_client.exists(self._key(vk_id)))

    async def mark_free_used(self, vk_id: int) -> None:
        await redis_client.set(self._key(vk_id), '1', ex=FREE_TRAUMA_TTL)
