'''Слоты техник: стартовый набор, лимиты и цены расширений.'''

from sqlalchemy import func, select

from app.infrastructure.models import SkillSlot


DEFAULT_SKILL_SLOTS = (('active', 0), ('passive', 0), ('passive', 1))
DEFAULT_PASSIVE_SKILL_SLOTS = 2
MAX_ACTIVE_SKILL_SLOTS = 3
PURCHASABLE_ACTIVE_SKILL_SLOTS = 2
ACTIVE_SKILL_SLOT_PRICE = 25_000
PASSIVE_SKILL_SLOT_BASE_PRICE = 25_000


async def ensure_skill_slots(session, player_id: int) -> None:
    '''Создать стартовые слоты только игроку, у которого их ещё вовсе нет.'''
    first = (await session.execute(
        select(SkillSlot.id).where(SkillSlot.player_id == player_id).limit(1)
    )).first()
    if first is not None:
        return
    for slot_type, slot_index in DEFAULT_SKILL_SLOTS:
        session.add(SkillSlot(player_id=player_id, slot_type=slot_type, slot_index=slot_index))
    await session.commit()


async def skill_slot_counts(session, player_id: int) -> tuple[int, int]:
    '''Вернуть количество активных и пассивных слотов игрока.'''
    rows = (await session.execute(
        select(SkillSlot.slot_type, func.count(SkillSlot.id))
        .where(SkillSlot.player_id == player_id)
        .group_by(SkillSlot.slot_type)
    )).all()
    counts = dict(rows)
    return counts.get('active', 0), counts.get('passive', 0)


def next_passive_slot_price(passive_count: int) -> int:
    '''Первый дополнительный пассивный слот — 25 000, далее цена удваивается.'''
    extra = max(0, passive_count - DEFAULT_PASSIVE_SKILL_SLOTS)
    return PASSIVE_SKILL_SLOT_BASE_PRICE * (2 ** extra)


async def next_passive_slot_index(session, player_id: int) -> int:
    maximum = (await session.execute(
        select(func.max(SkillSlot.slot_index)).where(
            SkillSlot.player_id == player_id,
            SkillSlot.slot_type == 'passive',
        )
    )).scalar_one()
    return (maximum if maximum is not None else -1) + 1
