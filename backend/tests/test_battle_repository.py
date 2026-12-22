import asyncio

from app.domain.engine import Combatant
from app.infrastructure.battle_repository import BattleRepository
from app.infrastructure.redis import redis_client


def make_monster() -> Combatant:
    return Combatant(name='Каменный страж', hp=40, max_hp=40, damage=6.0,
                     accuracy=5.0, agility=5.0, armor=3.0)


def test_save_and_get():
    async def run():
        repo = BattleRepository()
        await repo.save(999, make_monster())
        monster = await repo.get(999)
        assert monster is not None
        assert monster.name == 'Каменный страж'
        assert monster.hp == 40
        await repo.delete(999)
        assert await repo.get(999) is None
        await redis_client.connection_pool.disconnect()  # сбросить пул перед закрытием цикла

    asyncio.run(run())
