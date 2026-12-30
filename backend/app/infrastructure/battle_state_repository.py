from app.infrastructure.redis import redis_client


class BattleStateRepository:
    '''Временное состояние хода: небоевой слот, Преграда, Оковы Ци и заряды Печатей.'''

    _TTL_SECONDS = 6 * 60 * 60

    def _key(self, vk_id: int) -> str:
        return f'battle_state:{vk_id}'

    async def _get(self, vk_id: int, field: str) -> str | None:
        value = await redis_client.hget(self._key(vk_id), field)
        if isinstance(value, bytes):
            return value.decode()
        return value

    async def _set(self, vk_id: int, field: str, value: str = '1') -> None:
        await redis_client.hset(self._key(vk_id), field, value)
        await redis_client.expire(self._key(vk_id), self._TTL_SECONDS)

    async def _delete(self, vk_id: int, field: str) -> None:
        await redis_client.hdel(self._key(vk_id), field)

    async def is_noncombat_used(self, vk_id: int) -> bool:
        return await self._get(vk_id, 'noncombat_used') == '1'

    async def mark_noncombat_used(self, vk_id: int) -> None:
        await self._set(vk_id, 'noncombat_used')

    async def reset_turn(self, vk_id: int) -> None:
        '''Начать новый ход игрока: снова доступно одно небоевое действие.'''
        await self._delete(vk_id, 'noncombat_used')

    async def reset_battle(self, vk_id: int) -> None:
        await redis_client.delete(self._key(vk_id))

    async def is_seal_used(self, vk_id: int, kind: str) -> bool:
        return await self._get(vk_id, f'seal_used:{kind}') == '1'

    async def mark_seal_used(self, vk_id: int, kind: str) -> None:
        await self._set(vk_id, f'seal_used:{kind}')

    async def set_guard_pending(self, vk_id: int) -> None:
        await self._set(vk_id, 'guard_pending')

    async def consume_guard_pending(self, vk_id: int) -> bool:
        if await self._get(vk_id, 'guard_pending') != '1':
            return False
        await self._delete(vk_id, 'guard_pending')
        return True

    async def set_silence_turns(self, vk_id: int, turns: int) -> None:
        await self._set(vk_id, 'silence_turns', str(turns))

    async def silence_turns(self, vk_id: int) -> int:
        value = await self._get(vk_id, 'silence_turns')
        return int(value or 0)

    async def set_ward(self, vk_id: int, turns: int, percent: int) -> None:
        '''Включить снижение получаемого урона на несколько ходов врага.'''
        await self._set(vk_id, 'ward_turns', str(max(1, turns)))
        await self._set(vk_id, 'ward_percent', str(max(0, percent)))

    async def ward_damage_reduction(self, vk_id: int) -> int:
        turns = int(await self._get(vk_id, 'ward_turns') or 0)
        if turns <= 0:
            return 0
        return int(await self._get(vk_id, 'ward_percent') or 0)

    async def _tick_ward(self, vk_id: int) -> None:
        raw = await self._get(vk_id, 'ward_turns')
        if raw is None:
            return
        turns = int(raw)
        if turns <= 1:
            await self._delete(vk_id, 'ward_turns')
            await self._delete(vk_id, 'ward_percent')
        else:
            await self._set(vk_id, 'ward_turns', str(turns - 1))

    async def finish_enemy_turn(self, vk_id: int) -> None:
        '''После хода врага: новый небоевой слот, шаг Оков Ци и тик защиты.'''
        await self.reset_turn(vk_id)
        turns = await self.silence_turns(vk_id)
        if turns > 0:
            if turns == 1:
                await self._delete(vk_id, 'silence_turns')
            else:
                await self.set_silence_turns(vk_id, turns - 1)
        await self._tick_ward(vk_id)
