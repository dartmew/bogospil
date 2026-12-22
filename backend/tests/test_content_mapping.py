from app import seed
from app.domain import events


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


def test_skill_names_are_mapped():
    names = {s['key']: s['name'] for s in seed.SKILLS}
    assert names == {
        'power_strike': 'Рассекающий Меч',
        'fireball': 'Огненный Талисман',
        'quick_stab': 'Удар-Молния',
        'toughness': 'Закалка Тела',
        'strength_bonus': 'Культивация Ци',
        'agility_bonus': 'Шаг Ветра',
        'accuracy_bonus': 'Прозрение',
        'luck_bonus': 'Судьба',
        'armor_bonus': 'Железная Кожа',
    }


def test_event_texts_are_mapped():
    assert 'пустой зал' in events.EmptyRoomEvent.description.lower()
    assert 'демонические звери' in events.AttackEvent.description.lower()
    assert 'нефритовый сундук' in events.ChestEvent.description.lower()
    assert 'зверёк' in events.ThiefEvent.description.lower()
    assert 'лабиринт тумана' in events.LabyrinthEvent.description.lower()
    assert 'камень дао' in events.RuneStoneEvent.description.lower()
