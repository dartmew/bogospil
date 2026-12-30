from app import seed
from app.domain import events, game


def test_archetypes_are_mapped_to_xianxia_beasts():
    names = {a['key']: a['name'] for a in seed.ARCHETYPES}
    assert names == {
        'brute': 'Каменный страж',
        'runner': 'Волк-яогуай',
        'shooter': 'Теневая лиса',
    }


def test_equipment_names_are_mapped():
    names = {i['key']: i['name'] for i in seed.ITEMS}
    assert names['sword_t1'] == 'Деревянный меч'
    assert names['sword_t2'] == 'Стальной меч'
    assert names['body_t1'] == 'Тканевое одеяние'
    assert names['body_t2'] == 'Чешуйчатый доспех'


def test_food_and_artifact_are_replaced_by_seed_and_cores():
    items = {i['key']: i for i in seed.ITEMS}
    assert 'food_bread' not in items
    assert 'artifact_stat' not in items
    assert items['perennial_seed']['name'] == 'Многолетнее семечко'
    assert items['perennial_seed']['type'] == 'material'
    assert items['beast_core']['name'] == 'Ядро зверя'
    assert items['heavenly_core']['name'] == 'Небесное ядро'
    assert items['heavenly_core']['type'] == 'consumable'
    assert items['heavenly_core']['effects'] == {'permanent_stat': 1}
    assert game.GUARDIAN_BONUS_LOOT == 'heavenly_core'
    old_keys = {'food_bread', 'artifact_stat'}
    for table in game.LOOT_TABLES.values():
        assert old_keys.isdisjoint({key for key, _ in table})
    assert any(key == 'beast_core' for key, _ in game.LOOT_TABLES['brute'])
    assert any(key == 'beast_core' for key, _ in game.LOOT_TABLES['runner'])
    assert any(key == 'beast_core' for key, _ in game.LOOT_TABLES['shooter'])


def test_new_potions_materials_and_drops():
    items = {i['key']: i for i in seed.ITEMS}
    assert items['potion_hp']['effects'] == {'heal_percent': 50}
    assert items['potion_hp_t2']['name'] == 'Улучшенное зелье лечения'
    assert items['potion_hp_t2']['type'] == 'consumable'
    assert items['potion_hp_t2']['effects'] == {'heal_percent': 100}
    assert items['antidote']['type'] == 'consumable'
    assert items['antidote']['effects'] == {}
    for key, name in {
        'meat': 'Кусок мяса',
        'herb_spirit_grass': 'Духовная трава',
        'herb_blood_root': 'Кровавый корень',
        'herb_moonflower': 'Лунный цветок',
        'moon_dew': 'Лунная роса',
    }.items():
        assert items[key]['name'] == name
        assert items[key]['type'] == 'material'
        assert items[key]['stackable'] is True
    assert any(key == 'meat' for key, _ in game.LOOT_TABLES['runner'])
    assert any(key == 'meat' for key, _ in game.LOOT_TABLES['shooter'])
    assert any(key == 'herb_spirit_grass' for key, _ in game.LOOT_TABLES['runner'])
    assert any(key == 'herb_blood_root' for key, _ in game.LOOT_TABLES['brute'])
    assert any(key == 'herb_moonflower' for key, _ in game.LOOT_TABLES['shooter'])
    assert any(key == 'moon_dew' for key, _ in game.LOOT_TABLES['brute'])
    assert any(key == 'potion_hp_t2' for key, _ in game.LOOT_TABLES['guardian'])
    assert any(key == 'antidote' for key, _ in game.LOOT_TABLES['guardian'])
    assert any(key == 'beast_core' for key, _ in game.LOOT_TABLES['mimic'])


def test_skill_names_are_mapped():
    names = {s['key']: s['name'] for s in seed.SKILLS}
    assert names == {
        'power_strike': 'Мощный удар',
        'crosswind': 'Косой ветер',
        'fireball': 'Пламя меридианов',
        'ash_burst': 'Пепельный взрыв',
        'flame_fan': 'Огненный веер',
        'quick_stab': 'Удар из тени',
        'shadow_cut': 'Теневой разрез',
        'earth_weight': 'Тяжесть земли',
        'earth_cover': 'Земляной покров',
        'toughness': 'Закалка тела',
        'purse_guard': 'Оберег кошеля',
        'bully': 'Забияка',
        'quiet_rest': 'Тихий привал',
        'living_fire': 'Живой огонь',
        'smoke_trail': 'Дымный след',
        'weak_spot': 'Слабое место',
        'shadow_reply': 'Ответ из тени',
        'retaliation': 'Ответная тяжесть',
        'stone_stamina': 'Каменная стойкость',
    }
    assert sum(s['slot_type'] == 'active' for s in seed.SKILLS) == 9
    assert sum(s['slot_type'] == 'passive' for s in seed.SKILLS) == 10


def test_skill_book_titles_have_no_chinese_characters():
    assert seed.BOOK_TITLE_PREFIX == 'Книга техники: '
    for skill in seed.SKILLS:
        title = seed.BOOK_TITLE_PREFIX + skill['name']
        assert not any('\u4e00' <= char <= '\u9fff' for char in title)


def test_event_texts_are_mapped():
    assert 'пустой зал' in events.EmptyRoomEvent.description.lower()
    assert 'демонические звери' in events.AttackEvent.description.lower()
    assert 'нефритовый сундук' in events.ChestEvent.description.lower()
    assert 'зверёк' in events.ThiefEvent.description.lower()
    assert 'лабиринт тумана' in events.LabyrinthEvent.description.lower()
    assert 'камень дао' in events.RuneStoneEvent.description.lower()
