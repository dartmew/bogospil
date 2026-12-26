from typing import NamedTuple

from sqlalchemy import select

from app.application.statuses import StanceStatus
from app.infrastructure.db import async_session
from app.infrastructure.models import EquipmentSlot, Item, Player
from app.infrastructure.repositories import PlayerRepository


class StanceInfo(NamedTuple):
    key: str
    name: str
    description: str
    bonuses: dict[str, int]


STANCES: dict[str, StanceInfo] = {
    'slashing': StanceInfo(
        'slashing', 'Рубящая',
        'Широкий размах: +2 к урону оружия.',
        {'weapon_damage': 2},
    ),
    'piercing': StanceInfo(
        'piercing', 'Колющая',
        'Выверенный укол: +3 к Точности и +2 к пробиванию.',
        {'accuracy': 3, 'penetration': 2},
    ),
    'crushing': StanceInfo(
        'crushing', 'Дробящая',
        'Тяжёлый замах: +4 к урону оружия, −2 к Точности.',
        {'weapon_damage': 4, 'accuracy': -2},
    ),
    'focused': StanceInfo(
        'focused', 'Сосредоточенная',
        'Единение с Арканом: +3 к Концентрации.',
        {'concentration': 3},
    ),
    'fencing': StanceInfo(
        'fencing', 'Фехтовальная',
        'Выверенный клинок: +2 к Точности и +2 к броне.',
        {'accuracy': 2, 'armor': 2},
    ),
    'shadow': StanceInfo(
        'shadow', 'Теневая',
        'Скользящий в тени: +3 к Ловкости.',
        {'agility': 3},
    ),
    'defensive': StanceInfo(
        'defensive', 'Оборонительная',
        'Глухая защита: +3 к броне.',
        {'armor': 3},
    ),
    'mirror': StanceInfo(
        'mirror', 'Мерцающая',
        'Зыбкий образ: +2 к Ловкости и +2 к броне.',
        {'agility': 2, 'armor': 2},
    ),
}

STANCE_BONUS_KEYS = ('weapon_damage', 'accuracy', 'penetration', 'concentration', 'agility', 'armor')


def empty_stance_bonuses() -> dict[str, int]:
    return {key: 0 for key in STANCE_BONUS_KEYS}


def available_stances(eq_rows) -> set[str]:
    '''Стойки, которые открывает оружие в обеих руках.'''
    result: set[str] = set()
    for slot, item in eq_rows:
        if item is None:
            continue
        slot_name = getattr(slot, 'slot', slot)
        if slot_name not in ('main_hand', 'off_hand'):
            continue
        for key in (item.effects or {}).get('stances', []) or []:
            if key in STANCES:
                result.add(key)
    return result


def stance_bonuses(eq_rows, stance: str | None) -> dict[str, int]:
    '''Бонусы активной стойки; недоступная стойка ничего не даёт.'''
    if stance not in STANCES or stance not in available_stances(eq_rows):
        return empty_stance_bonuses()
    result = empty_stance_bonuses()
    for key, value in STANCES[stance].bonuses.items():
        result[key] += value
    return result


def _equipment_rows(session, player_id: int):
    return session.execute(
        select(EquipmentSlot, Item)
        .outerjoin(Item, EquipmentSlot.item_id == Item.id)
        .where(EquipmentSlot.player_id == player_id)
    )


async def get_available_stances(vk_id: int) -> list[str]:
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            return []
        rows = (await _equipment_rows(session, player.id)).all()
        return [key for key in STANCES if key in available_stances(rows)]


async def set_stance(vk_id: int, stance: str) -> tuple[StanceStatus, Player | None]:
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            return StanceStatus.UNAVAILABLE, None
        if stance not in STANCES:
            return StanceStatus.UNKNOWN, player
        rows = (await _equipment_rows(session, player.id)).all()
        if stance not in available_stances(rows):
            return StanceStatus.UNAVAILABLE, player
        if player.stance == stance:
            return StanceStatus.UNCHANGED, player
        player.stance = stance
        await session.commit()
        return StanceStatus.OK, player
