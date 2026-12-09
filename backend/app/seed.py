import asyncio

from sqlalchemy import func, select

from app.infrastructure.db import async_session
from app.infrastructure.models import Archetype, Item, Skill

ARCHETYPES = [
    {'key': 'brute', 'name': 'Громила', 'hp_mod': 1.5, 'damage_mod': 1.3, 'armor_mod': 1.5, 'agility_mod': 0.6, 'accuracy_mod': 1.0},
    {'key': 'runner', 'name': 'Бегун', 'hp_mod': 0.7, 'damage_mod': 0.9, 'armor_mod': 0.5, 'agility_mod': 1.5, 'accuracy_mod': 1.0},
    {'key': 'shooter', 'name': 'Стрелок', 'hp_mod': 0.9, 'damage_mod': 1.1, 'armor_mod': 0.8, 'agility_mod': 1.0, 'accuracy_mod': 1.3},
]

ITEMS = [
    {'key': 'sword_t1', 'name': 'Меч новобранца', 'type': 'weapon', 'tier': 1, 'effects': {'damage': 5}},
    {'key': 'sword_t2', 'name': 'Меч стражника', 'type': 'weapon', 'tier': 2, 'effects': {'damage': 12}},
    {'key': 'body_t1', 'name': 'Кожаный доспех', 'type': 'armor_body', 'tier': 1, 'effects': {'armor': 3}},
    {'key': 'body_t2', 'name': 'Стальной доспех', 'type': 'armor_body', 'tier': 2, 'effects': {'armor': 8}},
    {'key': 'potion_hp', 'name': 'Зелье лечения', 'type': 'consumable', 'tier': 1, 'stackable': True, 'effects': {'heal_percent': 100}},
    {'key': 'food_bread', 'name': 'Хлеб', 'type': 'food', 'tier': 1, 'stackable': True, 'effects': {'satiety': 100}},
    {'key': 'artifact_stat', 'name': 'Артефакт', 'type': 'artifact', 'tier': 1, 'stackable': True, 'effects': {'stat_bonus': 1}},
]

SKILLS = [
    # активные
    {'key': 'power_strike', 'name': 'Сильный удар', 'slot_type': 'active', 'effects': {'damage_mult': 2.0, 'cooldown': 2}},
    {'key': 'fireball', 'name': 'Огненный шар', 'slot_type': 'active', 'effects': {'damage': 15, 'cooldown': 3}},
    {'key': 'quick_stab', 'name': 'Быстрый укол', 'slot_type': 'active', 'effects': {'damage': 8, 'cooldown': 1}},
    # пассивные
    {'key': 'toughness', 'name': 'Живучесть', 'slot_type': 'passive', 'effects': {'hp_bonus_percent': 10}},
    {'key': 'strength_bonus', 'name': 'Сила', 'slot_type': 'passive', 'effects': {'strength_bonus': 2}},
    {'key': 'agility_bonus', 'name': 'Ловкость', 'slot_type': 'passive', 'effects': {'agility_bonus': 2}},
    {'key': 'accuracy_bonus', 'name': 'Точность', 'slot_type': 'passive', 'effects': {'accuracy_bonus': 2}},
    {'key': 'luck_bonus', 'name': 'Удача', 'slot_type': 'passive', 'effects': {'luck_bonus': 2}},
    {'key': 'armor_bonus', 'name': 'Броня', 'slot_type': 'passive', 'effects': {'armor_bonus': 3}},
]


async def seed():
    async with async_session() as session:
        if await session.scalar(select(func.count()).select_from(Archetype)) == 0:
            session.add_all([Archetype(**a) for a in ARCHETYPES])
        if await session.scalar(select(func.count()).select_from(Item)) == 0:
            session.add_all([Item(**i) for i in ITEMS])
        if await session.scalar(select(func.count()).select_from(Skill)) == 0:
            session.add_all([Skill(**s) for s in SKILLS])
        await session.flush()  # навыки получают id

        # книги-навыки: по одной книге на каждый навык
        skills = (await session.execute(select(Skill))).scalars().all()
        for skill in skills:
            book_key = f'book_{skill.key}'
            exists = (await session.execute(select(Item).where(Item.key == book_key))).scalar_one_or_none()
            if exists is None:
                session.add(Item(
                    key=book_key,
                    name=f'Книга: {skill.name}',
                    type='book',
                    rarity='rare',
                    tier=1,
                    effects={'skill_id': skill.id},
                    stackable=True,
                    description=f'Позволяет изучить навык «{skill.name}».',
                ))
        await session.commit()
        print('Seed завершён')


if __name__ == '__main__':
    asyncio.run(seed())