from app.infrastructure.redis import redis_client


class EventRepository:
    '''Состояние «открытого события» — пока не разрешено, «Исследовать» блокируется.'''

    def _key(self, vk_id: int) -> str:
        return f'event:{vk_id}'

    async def set_pending(self, vk_id: int) -> None:
        await redis_client.set(self._key(vk_id), '1')

    async def is_pending(self, vk_id: int) -> bool:
        return bool(await redis_client.exists(self._key(vk_id)))

    async def clear(self, vk_id: int) -> None:
        await redis_client.delete(self._key(vk_id))