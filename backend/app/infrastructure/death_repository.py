from app.infrastructure.redis import redis_client


class DeathRepository:
    '''Период «мёртвости» после гибели — блокирует «Исследовать».'''
    DEATH_SECONDS = 300  # 5 минут

    def _key(self, vk_id: int) -> str:
        return f'death:{vk_id}'

    async def mark_death(self, vk_id: int) -> None:
        await redis_client.set(self._key(vk_id), '1', ex=self.DEATH_SECONDS)

    async def remaining(self, vk_id: int) -> int | None:
        '''Осталось секунд блокировки или None, если игрок жив.'''
        ttl = await redis_client.ttl(self._key(vk_id))
        return ttl if ttl > 0 else None