import asyncio
import sys

from sqlalchemy import select

from app.infrastructure.db import async_session
from app.infrastructure.models import Archetype, Item, Skill

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ARCHETYPES = [
    {'key': 'brute', 'name': 'Каменный страж', 'hp_mod': 1.5, 'damage_mod': 1.3, 'armor_mod': 1.5, 'agility_mod': 0.6, 'accuracy_mod': 1.0},
    {'key': 'runner', 'name': 'Волк-яогуай', 'hp_mod': 0.7, 'damage_mod': 0.9, 'armor_mod': 0.5, 'agility_mod': 1.5, 'accuracy_mod': 1.0},
    {'key': 'shooter', 'name': 'Теневая лиса', 'hp_mod': 0.9, 'damage_mod': 1.1, 'armor_mod': 0.8, 'agility_mod': 1.0, 'accuracy_mod': 1.3},
]

ITEMS = [
    {'key': 'sword_t1', 'name': 'Деревянный меч', 'type': 'weapon', 'tier': 1, 'effects': {'damage': 5}},
    {'key': 'sword_t2', 'name': 'Стальной меч', 'type': 'weapon', 'tier': 2, 'effects': {'damage': 12}},
    {'key': 'body_t1', 'name': 'Тканевое одеяние', 'type': 'armor_body', 'tier': 1, 'effects': {'armor': 3}},
    {'key': 'body_t2', 'name': 'Чешуйчатый доспех', 'type': 'armor_body', 'tier': 2, 'effects': {'armor': 8}},
    {'key': 'potion_hp', 'name': 'Зелье лечения', 'type': 'consumable', 'tier': 1, 'stackable': True, 'effects': {'heal_percent': 50},
     'description': 'Восстанавливает 50% HP.'},
    {'key': 'potion_hp_t2', 'name': 'Улучшенное зелье лечения', 'type': 'consumable', 'tier': 2, 'rarity': 'uncommon',
     'stackable': True, 'effects': {'heal_percent': 100}, 'description': 'Улучшенное зелье: восстанавливает 100% HP.'},
    {'key': 'antidote', 'name': 'Антидот', 'type': 'consumable', 'tier': 1, 'stackable': True, 'effects': {},
     'description': 'Противоядие. Пока не имеет эффекта.'},
    {'key': 'perennial_seed', 'name': 'Многолетнее семечко', 'type': 'material', 'tier': 1, 'rarity': 'uncommon',
     'stackable': True, 'effects': {}, 'description': 'Кристалл-семя многолетнего растения. Пригодится для ростка.'},
    {'key': 'beast_core', 'name': 'Ядро зверя', 'type': 'material', 'tier': 1, 'rarity': 'common',
     'stackable': True, 'effects': {}, 'description': 'Ядро демонического зверя. Собирают для алхимии.'},
    {'key': 'heavenly_core', 'name': 'Небесное ядро', 'type': 'consumable', 'tier': 2, 'rarity': 'epic',
     'stackable': True, 'effects': {'permanent_stat': 1},
     'description': 'Съешь, чтобы навсегда получить +1 к одной характеристике на выбор: сила, ловкость, выносливость, удача или точность.'},
    {'key': 'meat', 'name': 'Кусок мяса', 'type': 'material', 'tier': 1, 'stackable': True, 'effects': {},
     'description': 'Свежий кусок мяса демонического зверя. Материал для алхимии и продажи.'},
    {'key': 'herb_spirit_grass', 'name': 'Духовная трава', 'type': 'material', 'tier': 1, 'rarity': 'uncommon',
     'stackable': True, 'effects': {}, 'description': 'Духовная трава. Материал для алхимии и продажи.'},
    {'key': 'herb_blood_root', 'name': 'Кровавый корень', 'type': 'material', 'tier': 1, 'rarity': 'uncommon',
     'stackable': True, 'effects': {}, 'description': 'Кровавый корень. Материал для алхимии и продажи.'},
    {'key': 'herb_moonflower', 'name': 'Лунный цветок', 'type': 'material', 'tier': 1, 'rarity': 'rare',
     'stackable': True, 'effects': {}, 'description': 'Лунный цветок. Материал для алхимии и продажи.'},
    {'key': 'moon_dew', 'name': 'Лунная роса', 'type': 'material', 'tier': 1, 'rarity': 'rare',
     'stackable': True, 'effects': {}, 'description': 'Лунная роса. Редкий алхимический материал.'},
]

SKILLS = [
    # активные
    {'key': 'power_strike', 'name': 'Рассекающий Меч', 'slot_type': 'active', 'effects': {'damage_mult': 2.0, 'cooldown': 2}},
    {'key': 'fireball', 'name': 'Огненный Талисман', 'slot_type': 'active', 'effects': {'damage': 15, 'cooldown': 3}},
    {'key': 'quick_stab', 'name': 'Удар-Молния', 'slot_type': 'active', 'effects': {'damage': 8, 'cooldown': 1}},
    # пассивные
    {'key': 'toughness', 'name': 'Закалка Тела', 'slot_type': 'passive', 'effects': {'hp_bonus_percent': 10}},
    {'key': 'strength_bonus', 'name': 'Культивация Ци', 'slot_type': 'passive', 'effects': {'strength_bonus': 2}},
    {'key': 'agility_bonus', 'name': 'Шаг Ветра', 'slot_type': 'passive', 'effects': {'agility_bonus': 2}},
    {'key': 'accuracy_bonus', 'name': 'Прозрение', 'slot_type': 'passive', 'effects': {'accuracy_bonus': 2}},
    {'key': 'luck_bonus', 'name': 'Судьба', 'slot_type': 'passive', 'effects': {'luck_bonus': 2}},
    {'key': 'armor_bonus', 'name': 'Железная Кожа', 'slot_type': 'passive', 'effects': {'armor_bonus': 3}},
]


LEGACY_ITEM_KEYS = {
    'food_bread': 'perennial_seed',
    'artifact_stat': 'heavenly_core',
}


async def _migrate_legacy_item_keys(session):
    '''Перенести старые ключи предметов на новые, сохранив item.id и запасы игроков.'''
    for old_key, new_key in LEGACY_ITEM_KEYS.items():
        old = (await session.execute(select(Item).where(Item.key == old_key))).scalar_one_or_none()
        if old is None:
            continue
        exists = (await session.execute(select(Item).where(Item.key == new_key))).scalar_one_or_none()
        if exists is None:
            old.key = new_key


async def _upsert(session, model, rows):
    '''Создать недостающие записи и синхронизировать поля существующих по key.

    Так повторный seed обновляет имена/характеристики после правок лора,
    а не только заполняет пустую БД.
    '''
    existing = {row.key: row for row in (await session.execute(select(model))).scalars().all()}
    for data in rows:
        obj = existing.get(data['key'])
        if obj is None:
            session.add(model(**data))
            continue
        for field, value in data.items():
            if field != 'key' and getattr(obj, field) != value:
                setattr(obj, field, value)


async def seed():
    async with async_session() as session:
        await _migrate_legacy_item_keys(session)
        await _upsert(session, Archetype, ARCHETYPES)
        await _upsert(session, Item, ITEMS)
        await _upsert(session, Skill, SKILLS)
        await session.flush()  # навыки получают id

        # книги-навыки: по одной книге на каждый навык; имена и описания синхронизируем
        skills = (await session.execute(select(Skill))).scalars().all()
        for skill in skills:
            book_key = f'book_{skill.key}'
            exists = (await session.execute(select(Item).where(Item.key == book_key))).scalar_one_or_none()
            if exists is None:
                session.add(Item(
                    key=book_key,
                    name=f'秘籍: {skill.name}',
                    type='book',
                    rarity='rare',
                    tier=1,
                    effects={'skill_id': skill.id},
                    stackable=True,
                    description=f'Позволяет изучить технику «{skill.name}».',
                ))
            else:
                exists.name = f'秘籍: {skill.name}'
                exists.effects = {'skill_id': skill.id}
                exists.description = f'Позволяет изучить технику «{skill.name}».'
        await session.commit()
        print('Seed завершён')


if __name__ == '__main__':
    asyncio.run(seed())
