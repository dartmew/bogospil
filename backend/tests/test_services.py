from types import SimpleNamespace

from app.application.combat_stats import equipment_bonuses, passive_bonuses, to_domain_archetype
from app.application.inventory import can_add_item


def _eq(slot_name: str, effects):
    """Фейковая пара (EquipmentSlot, Item) — ровно то, что возвращает SQLAlchemy."""
    return (SimpleNamespace(slot=slot_name), SimpleNamespace(effects=effects))


def test_equipment_bonuses_weapon_and_armor():
    rows = [
        _eq('weapon', {'damage': 5, 'penetration': 1}),
        _eq('body', {'armor': 3}),
        _eq('head', {'armor': 2}),
    ]
    b = equipment_bonuses(rows)
    assert b['weapon_damage'] == 5
    assert b['penetration'] == 1
    assert b['armor'] == 5          # 3 + 2
    assert b['luck_bonus'] == 0
    assert b['accuracy_bonus'] == 0


def test_equipment_bonuses_jewelry():
    rows = [
        _eq('necklace', {'luck_bonus': 2, 'accuracy_bonus': 1}),
        _eq('ring1', {'luck_bonus': 1}),
    ]
    b = equipment_bonuses(rows)
    assert b['luck_bonus'] == 3     # 2 + 1
    assert b['accuracy_bonus'] == 1
    assert b['weapon_damage'] == 0
    assert b['armor'] == 0
    assert b['penetration'] == 0


def test_equipment_bonuses_empty_slot_and_missing_effects():
    rows = [
        (SimpleNamespace(slot='ring2'), None),  # пустой слот (item is None)
        _eq('weapon', {}),                      # нет ключей effects
        _eq('weapon', None),                    # effects = None
    ]
    b = equipment_bonuses(rows)
    assert b['weapon_damage'] == 0
    assert b['armor'] == 0
    assert b['penetration'] == 0
    assert b['luck_bonus'] == 0
    assert b['accuracy_bonus'] == 0


def test_passive_bonuses_sums_stats():
    b = passive_bonuses([
        {'strength_bonus': 2},
        {'strength_bonus': 1, 'armor_bonus': 3},
        {'hp_bonus_percent': 10},
        {},
        None,
    ])
    assert b['strength'] == 3
    assert b['armor'] == 3
    assert b['hp_bonus_percent'] == 10
    assert b['agility'] == 0
    assert b['luck'] == 0
    assert b['accuracy'] == 0


def test_can_add_item():
    assert can_add_item(True, True, 10) is True     # стакается поверх, даже если 10/10
    assert can_add_item(True, False, 10) is False   # стакается, но предмета ещё нет → нужна ячейка
    assert can_add_item(False, False, 10) is False  # нестакается + полон
    assert can_add_item(False, False, 9) is True    # есть место


def test_equipment_bonuses_ignores_unknown_slot():
    rows = [
        _eq('boots', {'armor': 10}),   # неизвестный слот — игнорируется
        _eq('weapon', {'damage': 4}),
    ]
    b = equipment_bonuses(rows)
    assert b['armor'] == 0
    assert b['weapon_damage'] == 4


def test_passive_bonuses_ignores_unknown_keys():
    b = passive_bonuses([
        {'strength_bonus': 2},
        {'unknown_bonus': 99},   # нет в PASSIVE_STAT_KEYS — игнорируется
    ])
    assert b['strength'] == 2
    assert b['agility'] == 0


def test_to_domain_archetype_maps_fields():
    orm = SimpleNamespace(key='brute', name='Каменный страж', hp_mod=1.5, damage_mod=1.3,
                          armor_mod=1.5, agility_mod=0.6, accuracy_mod=1.0)
    a = to_domain_archetype(orm)
    assert a.key == 'brute'
    assert a.name == 'Каменный страж'
    assert a.hp_mod == 1.5
    assert a.damage_mod == 1.3
    assert a.armor_mod == 1.5
    assert a.agility_mod == 0.6
    assert a.accuracy_mod == 1.0
