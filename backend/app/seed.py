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
    {'key': 'sword_t1', 'name': 'Деревянный меч', 'type': 'weapon', 'tier': 1,
     'effects': {'damage': 5, 'grip': 'one_hand', 'weapon_type': 'sword', 'dual_wield': True, 'stances': ['slashing', 'fencing']}},
    {'key': 'sword_t2', 'name': 'Стальной меч', 'type': 'weapon', 'tier': 2,
     'effects': {'damage': 12, 'grip': 'one_hand', 'weapon_type': 'sword', 'dual_wield': True, 'stances': ['slashing', 'fencing']}},
    {'key': 'dagger_t1', 'name': 'Кинжал ученика', 'type': 'weapon', 'tier': 1, 'rarity': 'uncommon',
     'effects': {'damage': 3, 'accuracy_bonus': 2, 'grip': 'one_hand', 'weapon_type': 'dagger',
                 'dual_wield': True, 'stances': ['piercing', 'shadow']}},
    {'key': 'club_t1', 'name': 'Каменная булава', 'type': 'weapon', 'tier': 1, 'rarity': 'uncommon',
     'effects': {'damage': 7, 'accuracy_bonus': -1, 'grip': 'one_hand', 'weapon_type': 'club',
                 'dual_wield': False, 'stances': ['crushing', 'defensive']}},
    {'key': 'greatsword_t1', 'name': 'Двуручный меч', 'type': 'weapon', 'tier': 1, 'rarity': 'uncommon',
     'effects': {'damage': 15, 'accuracy_bonus': -2, 'grip': 'two_hand', 'weapon_type': 'sword',
                 'dual_wield': False, 'stances': ['slashing', 'fencing']}},
    {'key': 'arcane_t1', 'name': 'Аркан', 'type': 'weapon', 'tier': 1, 'rarity': 'rare',
     'effects': {'damage': 2, 'concentration_bonus': 5, 'grip': 'one_hand', 'weapon_type': 'arcane',
                 'dual_wield': False, 'stances': ['focused', 'mirror']}},
    {'key': 'seal_guard', 'name': 'Печать преграды', 'type': 'seal', 'tier': 1, 'rarity': 'uncommon',
     'effects': {'seal': 'guard', 'charges_per_battle': 1}},
    {'key': 'seal_silence', 'name': 'Печать безмолвия', 'type': 'seal', 'tier': 1, 'rarity': 'uncommon',
     'effects': {'seal': 'silence', 'charges_per_battle': 1}},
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
     'description': 'Съешь, чтобы навсегда получить +1 к основному стату на выбор: сила, ловкость, выносливость или концентрация.'},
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
    {'key': 'cult_heavenly_blade', 'name': 'Небесный клинок', 'type': 'cultivation_technique',
     'tier': 10, 'rarity': 'epic', 'effects': {
         'required_level': 10,
         'growth': {'strength': 1.25, 'concentration': 0.80},
         'physical_damage_percent': 15, 'penetration_bonus': 2,
         'accuracy_bonus': -2, 'armor_percent': -15,
     }, 'description': 'Путь предельной остроты. Рост Силы ×1.25, рост Концентрации ×0.80. '
                      '+15% физического урона и +2 пробивания; −2 к Точности и −15% брони.'},
    {'key': 'cult_wind_shadow', 'name': 'Тень на ветру', 'type': 'cultivation_technique',
     'tier': 10, 'rarity': 'epic', 'effects': {
         'required_level': 10,
         'growth': {'agility': 1.25, 'endurance': 0.80},
         'crit_chance_bonus': 5, 'crit_damage_bonus': 0.25, 'escape_chance_bonus': 10,
         'hp_bonus_percent': -15, 'armor_percent': -15,
     }, 'description': 'Путь молниеносного удара. Рост Ловкости ×1.25, рост Выносливости ×0.80. '
                      '+5 п.п. шанса крита, критический урон ×1.75 и +10 п.п. к побегу; '
                      '−15% максимального HP и −15% брони.'},
    {'key': 'cult_immovable_rock', 'name': 'Незыблемая скала', 'type': 'cultivation_technique',
     'tier': 10, 'rarity': 'epic', 'effects': {
         'required_level': 10,
         'growth': {'endurance': 1.25, 'agility': 0.80},
         'armor_percent': 15, 'damage_taken_percent': -10,
         'agility_bonus': -2, 'all_damage_percent': -15,
     }, 'description': 'Путь несокрушимой плоти. Рост Выносливости ×1.25, рост Ловкости ×0.80. '
                      '+15% брони и −10% получаемого урона; −2 Ловкости и −15% всего исходящего урона.'},
    {'key': 'cult_heart_flame', 'name': 'Пламя сердца', 'type': 'cultivation_technique',
     'tier': 10, 'rarity': 'epic', 'effects': {
         'required_level': 10,
         'growth': {'concentration': 1.25, 'strength': 0.80},
         'spell_damage_percent': 20, 'burn_turns_bonus': 1,
         'physical_damage_percent': -15, 'armor_percent': -15,
     }, 'description': 'Путь внутреннего огня. Рост Концентрации ×1.25, рост Силы ×0.80. '
                      '+20% урона заклинаний и горение длится на 1 тик дольше; '
                      '−15% физического урона и −15% брони.'},
    {'key': 'cult_qi_circulation', 'name': 'Круговорот Ци', 'type': 'cultivation_technique',
     'tier': 10, 'rarity': 'epic', 'effects': {
         'required_level': 10,
         'growth': {'agility': 1.15, 'concentration': 1.15, 'strength': 0.85, 'endurance': 0.85},
         'cooldown_delta': -1, 'skill_damage_percent': -15, 'hp_bonus_percent': -15,
     }, 'description': 'Путь стремительного потока. Рост Ловкости и Концентрации ×1.15, '
                      'рост Силы и Выносливости ×0.85. −1 ход к кулдауну активных техник '
                      '(не ниже 1), но −15% урона активных техник и −15% максимального HP.'},
]

SKILLS = [
    # Общие активные техники
    {'key': 'power_strike', 'name': 'Мощный удар', 'slot_type': 'active',
     'effects': {'power': 'attack', 'power_mult': 2.0, 'cooldown': 2},
     'description': 'Мощный удар: 200% урона атаки. Перезарядка 2 хода.'},
    {'key': 'crosswind', 'name': 'Косой ветер', 'slot_type': 'active',
     'effects': {'power': 'attack', 'power_mult': 1.35, 'armor_ignore_percent': 50, 'cooldown': 2},
     'description': 'Косой ветер: 135% урона атаки, игнорирует половину брони цели. Перезарядка 2 хода.'},
    # Активные техники архетипов
    {'key': 'fireball', 'name': 'Пламя меридианов', 'slot_type': 'active',
     'effects': {'power': 'spell', 'power_mult': 1.5, 'burn_percent': 30, 'burn_turns': 2, 'cooldown': 3},
     'description': 'Пламя меридианов: 150% силы заклинаний, поджигает цель на 2 хода. Перезарядка 3 хода.'},
    {'key': 'ash_burst', 'name': 'Пепельный взрыв', 'slot_type': 'active',
     'effects': {'power': 'spell', 'power_mult': 2.0, 'cooldown': 4,
                 'burn_bonus_percent': 40, 'consume_burn': True},
     'description': 'Пепельный взрыв: 200% силы заклинаний. По горящей цели урон +40%, после чего горение снимается. Перезарядка 4 хода.'},
    {'key': 'flame_fan', 'name': 'Огненный веер', 'slot_type': 'active',
     'effects': {'power': 'spell', 'power_mult': 1.0, 'burn_percent': 18, 'burn_turns': 2, 'cooldown': 2},
     'description': 'Огненный веер: 100% силы заклинаний, поджигает цель на 2 хода (18% нанесённого урона за тик). Перезарядка 2 хода.'},
    {'key': 'quick_stab', 'name': 'Удар из тени', 'slot_type': 'active',
     'effects': {'power': 'agility', 'power_mult': 1.35, 'crit_chance_bonus': 10, 'cooldown': 1},
     'description': 'Удар из тени: 135% силы ловкача, шанс крита повышен на 10%. Перезарядка 1 ход.'},
    {'key': 'shadow_cut', 'name': 'Теневой разрез', 'slot_type': 'active',
     'effects': {'power': 'agility', 'power_mult': 2.0, 'crit_chance_bonus': 15,
                 'armor_ignore_percent': 50, 'cooldown': 3},
     'description': 'Теневой разрез: 200% силы ловкача, +15 п.п. шанса крита, игнорирует половину брони цели. Перезарядка 3 хода.'},
    {'key': 'earth_weight', 'name': 'Тяжесть земли', 'slot_type': 'active',
     'effects': {'power': 'fortitude', 'power_mult': 1.7, 'cooldown': 2},
     'description': 'Тяжесть земли: 170% силы стойкости (от max HP и брони). Перезарядка 2 хода.'},
    {'key': 'earth_cover', 'name': 'Земляной покров', 'slot_type': 'active',
     'effects': {'ward_percent': 40, 'ward_turns': 2, 'cooldown': 4},
     'description': 'Земляной покров: на 2 хода врага получаемый урон снижается на 40%. Перезарядка 4 хода.'},
    # Общие пассивные техники
    {'key': 'toughness', 'name': 'Закалка тела', 'slot_type': 'passive', 'effects': {'hp_bonus_percent': 10},
     'description': 'Закалка тела: +10% к максимальному здоровью.'},
    {'key': 'purse_guard', 'name': 'Оберег кошеля', 'slot_type': 'passive', 'effects': {'purse_guard': 1},
     'description': 'Оберег кошеля: зверёк-воришка не может украсть у тебя золото.'},
    {'key': 'bully', 'name': 'Забияка', 'slot_type': 'passive', 'effects': {'encounter_bonus_percent': 25},
     'description': 'Забияка: шанс встречи с врагом при исследовании Башни выше на 25%.'},
    {'key': 'quiet_rest', 'name': 'Тихий привал', 'slot_type': 'passive', 'effects': {'quiet_rest': 1},
     'description': 'Тихий привал: отдых в Башне проходит без нападений.'},
    # Пассивные техники мага
    {'key': 'living_fire', 'name': 'Живой огонь', 'slot_type': 'passive', 'effects': {'burn_spell_bonus_percent': 20},
     'description': 'Живой огонь: пока цель горит, твои заклинания наносят на 20% больше урона.'},
    {'key': 'smoke_trail', 'name': 'Дымный след', 'slot_type': 'passive', 'effects': {'burn_damage_reduction_percent': 20},
     'description': 'Дымный след: пока цель горит, её удары по тебе наносят на 20% меньше урона.'},
    # Пассивные техники ловкача
    {'key': 'weak_spot', 'name': 'Слабое место', 'slot_type': 'passive', 'effects': {'crit_damage_bonus': 0.25},
     'description': 'Слабое место: критические удары наносят на 25% больше урона.'},
    {'key': 'shadow_reply', 'name': 'Ответ из тени', 'slot_type': 'passive', 'effects': {'dodge_counter_percent': 40},
     'description': 'Ответ из тени: при уклонении ты наносишь встречный удар силой 40% силы ловкача.'},
    # Пассивные техники танка
    {'key': 'retaliation', 'name': 'Ответная тяжесть', 'slot_type': 'passive', 'effects': {'retaliation_percent': 20},
     'description': 'Ответная тяжесть: возвращает 20% полученного урона нападающему.'},
    {'key': 'stone_stamina', 'name': 'Каменная стойкость', 'slot_type': 'passive', 'effects': {'low_hp_damage_reduction_percent': 20},
     'description': 'Каменная стойкость: при HP ниже 50% получаемый урон снижается на 20%.'},
]


LEGACY_ITEM_KEYS = {
    'food_bread': 'perennial_seed',
    'artifact_stat': 'heavenly_core',
}

BOOK_TITLE_PREFIX = 'Книга техники: '

LEGACY_SKILL_KEYS = {
    'strength_bonus': 'living_fire',
    'agility_bonus': 'smoke_trail',
    'accuracy_bonus': 'weak_spot',
    'luck_bonus': 'shadow_reply',
    'armor_bonus': 'retaliation',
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


async def _migrate_legacy_skill_keys(session):
    '''Переименовать прежние ключи навыков и книг, сохранив изученные книги и слоты.'''
    for old_key, new_key in LEGACY_SKILL_KEYS.items():
        old = (await session.execute(select(Skill).where(Skill.key == old_key))).scalar_one_or_none()
        if old is not None:
            exists = (await session.execute(select(Skill).where(Skill.key == new_key))).scalar_one_or_none()
            if exists is None:
                old.key = new_key
        old_book = (await session.execute(select(Item).where(Item.key == f'book_{old_key}'))).scalar_one_or_none()
        if old_book is not None:
            exists_book = (await session.execute(select(Item).where(Item.key == f'book_{new_key}'))).scalar_one_or_none()
            if exists_book is None:
                old_book.key = f'book_{new_key}'
    await session.flush()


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
        await _migrate_legacy_skill_keys(session)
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
                    name=f'{BOOK_TITLE_PREFIX}{skill.name}',
                    type='book',
                    rarity='rare',
                    tier=1,
                    effects={'skill_id': skill.id},
                    stackable=True,
                    description=f'{skill.description} Позволяет изучить технику «{skill.name}».',
                ))
            else:
                exists.name = f'{BOOK_TITLE_PREFIX}{skill.name}'
                exists.effects = {'skill_id': skill.id}
                exists.description = f'{skill.description} Позволяет изучить технику «{skill.name}».'
        await session.commit()
        print('Seed завершён')


if __name__ == '__main__':
    asyncio.run(seed())
