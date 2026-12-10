import json

from app.infrastructure.redis import redis_client


class SkillCooldownRepository:
    '''Кулдауны активных навыков (Redis: dict skill_id -> остаток ходов).'''

    def _key(self, vk_id: int) -> str:
        return f'skill_cds:{vk_id}'

    async def get(self, vk_id: int) -> dict:
        raw = await redis_client.get(self._key(vk_id))
        return json.loads(raw) if raw else {}

    async def save(self, vk_id: int, cds: dict) -> None:
        await redis_client.set(self._key(vk_id), json.dumps(cds))

    async def clear(self, vk_id: int) -> None:
        await redis_client.delete(self._key(vk_id))

    async def tick(self, vk_id: int) -> None:
        '''Уменьшить все кулдауны на один ход.'''
        cds = await self.get(vk_id)
        cds = {k: v - 1 for k, v in cds.items() if v > 1}
        if cds:
            await self.save(vk_id, cds)
        else:
            await self.clear(vk_id)