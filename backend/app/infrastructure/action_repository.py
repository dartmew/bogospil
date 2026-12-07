from app.infrastructure.redis import redis_client


class ActionRepository:
    '''Состояние «действие выполняется» — блокирует другие действия на время задержки.'''

    def _key(self, vk_id: int) -> str:
        return f'busy:{vk_id}'

    async def try_claim(self, vk_id: int, ttl: int) -> bool:
        '''Атомарно занять слот. True — занял, False — уже занят.'''
        return bool(await redis_client.set(self._key(vk_id), '1', ex=ttl, nx=True))

    async def is_busy(self, vk_id: int) -> bool:
        return bool(await redis_client.exists(self._key(vk_id)))