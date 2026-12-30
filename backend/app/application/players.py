import random

from sqlalchemy import select

from app.application.combat_stats import max_hp_for
from app.application.inventory import add_item_to_inventory
from app.infrastructure.db import async_session
from app.infrastructure.models import Item, Player
from app.infrastructure.repositories import PlayerRepository


STARTING_KIT = [
    ('potion_hp', 2),
    ('sword_t1', 1),
    ('book_power_strike', 1),
]


async def _grant_starting_kit(session, player: Player) -> None:
    '''Стартовый набор при первом входе.'''
    for key, quantity in STARTING_KIT:
        item = (await session.execute(select(Item).where(Item.key == key))).scalar_one_or_none()
        if item is None:
            continue
        for _ in range(quantity):
            await add_item_to_inventory(session, player.id, item)
    await session.commit()


async def _get_or_create_player(session, vk_id: int) -> Player:
    '''Достать игрока из сессии или создать (с выдачей стартового набора).'''
    repo = PlayerRepository(session)
    player = await repo.get_by_vk_id(vk_id)
    if player is None:
        player = await repo.create(vk_id)
        await _grant_starting_kit(session, player)
    return player


async def get_or_create_player(vk_id: int) -> Player:
    async with async_session() as session:
        return await _get_or_create_player(session, vk_id)


async def get_player(vk_id: int) -> Player | None:
    async with async_session() as session:
        repo = PlayerRepository(session)
        return await repo.get_by_vk_id(vk_id)


async def get_player_max_hp(vk_id: int) -> int:
    '''Максимальный HP игрока с учётом экипировки, пассивок и еды (для отображения).'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            return 0
        return await max_hp_for(session, player)


STAT_DISPLAY = {
    'strength': 'Силу', 'agility': 'Ловкость',
    'endurance': 'Выносливость', 'concentration': 'Концентрацию',
}


def apply_death_penalty(player: Player) -> str | None:
    '''Последствия смерти: травма, снятый пищевой бафф и 25% потеря одной статы.

    Кулдаун особых блюд смерть не сбрасывает.
    Возвращает название потерянного стата (или None).'''
    player.trauma_count += 1
    player.hp = 0
    player.food_buff_stat = None
    player.food_buff_until = None
    if random.random() < 0.25:
        stat = random.choice(list(STAT_DISPLAY))
        current = getattr(player, stat)
        if current > 5:
            setattr(player, stat, current - 1)
            return STAT_DISPLAY[stat]
    return None
