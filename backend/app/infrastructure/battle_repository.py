import json

from app.domain.engine import Combatant
from app.infrastructure.redis import redis_client


class BattleRepository:
    def _key(self, vk_id: int) -> str:
        return f'battle:{vk_id}'

    async def save(self, vk_id: int, monster: Combatant, ttl: int = 1800) -> None:
        await redis_client.set(self._key(vk_id), json.dumps(monster.__dict__), ex=ttl)

    async def get(self, vk_id: int) -> Combatant | None:
        raw = await redis_client.get(self._key(vk_id))
        if raw is None:
            return None
        return Combatant(**json.loads(raw))

    async def delete(self, vk_id: int) -> None:
        await redis_client.delete(self._key(vk_id))