'''Техники культивации: редкие техники, дающие обмен модификаторами.'''

from sqlalchemy import select

from app.infrastructure.models import EquipmentSlot, Item


CULTIVATION_SLOT = 'cultivation_technique'
CULTIVATION_LEVEL_REQUIRED = 10
TRAINING_STATS = ('strength', 'agility', 'endurance', 'concentration')

# Цена всегда двойная: золото и репутация списываются одновременно.
CULTIVATION_PRICES: dict[str, tuple[int, int]] = {
    'cult_heavenly_blade': (3000, 500),
    'cult_wind_shadow': (3000, 500),
    'cult_immovable_rock': (3000, 500),
    'cult_heart_flame': (3500, 600),
    'cult_qi_circulation': (4000, 700),
}
CULTIVATION_KEYS = tuple(CULTIVATION_PRICES)


def training_growth_multiplier(effects: dict | None, stat: str) -> float:
    '''Множитель накопления прогресса нужного стата от надетой техники.'''
    if stat not in TRAINING_STATS:
        return 1.0
    growth = (effects or {}).get('growth') or {}
    try:
        value = float(growth.get(stat, 1.0))
    except (TypeError, ValueError):
        return 1.0
    return max(0.05, value)


async def equipped_cultivation_effects(session, player_id: int) -> dict:
    '''Эффекты техники в слоте cultivation_technique или пустой словарь.'''
    effects = (await session.execute(
        select(Item.effects)
        .join(EquipmentSlot, EquipmentSlot.item_id == Item.id)
        .where(
            EquipmentSlot.player_id == player_id,
            EquipmentSlot.slot == CULTIVATION_SLOT,
        )
    )).scalar_one_or_none()
    return effects if isinstance(effects, dict) else {}
