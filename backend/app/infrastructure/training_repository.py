from app.infrastructure.redis import redis_client


class TrainingRepository:
    '''Общий лимит прогресса тренировки на один бой.'''

    def _key(self, vk_id: int) -> str:
        return f'training_gain:{vk_id}'

    async def add_capped(self, vk_id: int, amount: float, cap: float) -> float:
        '''Начислить не больше остатка лимита. Возвращает фактически начисленное.'''
        used = float(await redis_client.get(self._key(vk_id)) or 0.0)
        allowed = min(amount, max(0.0, cap - used))
        if allowed <= 0:
            return 0.0
        await redis_client.incrbyfloat(self._key(vk_id), allowed)
        return allowed

    async def clear(self, vk_id: int) -> None:
        await redis_client.delete(self._key(vk_id))
