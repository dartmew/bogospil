from types import SimpleNamespace

from app.application.combat_stats import equipment_bonuses
from app.application.equipment import can_equip_in_slot, validate_hand_layout


def item(item_type='weapon', **effects):
    return SimpleNamespace(type=item_type, effects=effects)


def test_two_one_handed_blades_can_be_paired():
    sword = item(grip='one_hand', weapon_type='sword', dual_wield=True)
    dagger = item(grip='one_hand', weapon_type='dagger', dual_wield=True)

    assert validate_hand_layout(sword, dagger) is None
    assert validate_hand_layout(sword, sword) is None


def test_two_handed_weapon_blocks_offhand():
    greatsword = item(grip='two_hand', weapon_type='sword')
    seal = item('seal', seal='guard')

    assert validate_hand_layout(greatsword, None) is None
    assert 'Двуручное' in validate_hand_layout(greatsword, seal)


def test_arcane_allows_seal_but_not_pair_of_foci():
    arcane = item(grip='one_hand', weapon_type='arcane', concentration_bonus=5)
    seal = item('seal', seal='guard')
    sword = item(grip='one_hand', weapon_type='sword', dual_wield=True)

    assert validate_hand_layout(arcane, seal) is None
    assert 'парой' in validate_hand_layout(arcane, sword)
    assert can_equip_in_slot(arcane, 'main_hand') is True
    assert can_equip_in_slot(arcane, 'off_hand') is False
    assert can_equip_in_slot(seal, 'main_hand') is False


def test_seal_and_second_weapon_require_one_handed_main_weapon():
    seal = item('seal', seal='silence')
    sword = item(grip='one_hand', weapon_type='sword', dual_wield=True)
    greatsword = item(grip='two_hand', weapon_type='sword')

    assert 'Печать' in validate_hand_layout(None, seal)
    assert 'Второе оружие' in validate_hand_layout(None, sword)
    assert can_equip_in_slot(seal, 'off_hand') is True
    assert can_equip_in_slot(greatsword, 'off_hand') is False


def test_both_hands_add_damage_and_secondary_bonuses():
    rows = [
        (SimpleNamespace(slot='main_hand'), SimpleNamespace(effects={'damage': 5, 'accuracy_bonus': 1})),
        (SimpleNamespace(slot='off_hand'), SimpleNamespace(effects={
            'damage': 3, 'penetration': 2, 'accuracy_bonus': 2, 'concentration_bonus': 5,
        })),
    ]

    bonuses = equipment_bonuses(rows)

    assert bonuses['weapon_damage'] == 8
    assert bonuses['penetration'] == 2
    assert bonuses['accuracy_bonus'] == 3
    assert bonuses['concentration_bonus'] == 5
