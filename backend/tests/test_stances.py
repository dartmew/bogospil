from types import SimpleNamespace

from app import seed
from app.application.stances import available_stances, empty_stance_bonuses, stance_bonuses


def eq(slot, stances):
    return SimpleNamespace(slot=slot), SimpleNamespace(effects={'stances': stances})


def test_available_stances_come_from_both_hands():
    rows = [eq('main_hand', ['slashing']), eq('off_hand', ['piercing'])]
    assert available_stances(rows) == {'slashing', 'piercing'}


def test_stance_bonuses_require_matching_weapon():
    rows = [eq('main_hand', ['slashing'])]
    assert stance_bonuses(rows, 'slashing')['weapon_damage'] == 2
    assert stance_bonuses(rows, 'piercing') == empty_stance_bonuses()
    assert stance_bonuses(rows, None)['weapon_damage'] == 0


def test_stance_bonuses_match_agreed_starting_values():
    piercing = [eq('main_hand', ['piercing'])]
    crushing = [eq('main_hand', ['crushing'])]
    focused = [eq('main_hand', ['focused'])]

    assert stance_bonuses(piercing, 'piercing') == {
        'weapon_damage': 0, 'accuracy': 3, 'penetration': 2, 'concentration': 0,
        'agility': 0, 'armor': 0,
    }
    assert stance_bonuses(crushing, 'crushing')['accuracy'] == -2
    assert stance_bonuses(crushing, 'crushing')['weapon_damage'] == 4
    assert stance_bonuses(focused, 'focused')['concentration'] == 3


def test_second_stances_have_distinct_survivability_profiles():
    fencing = [eq('main_hand', ['fencing'])]
    shadow = [eq('main_hand', ['shadow'])]
    defensive = [eq('main_hand', ['defensive'])]
    mirror = [eq('main_hand', ['mirror'])]

    assert stance_bonuses(fencing, 'fencing')['accuracy'] == 2
    assert stance_bonuses(fencing, 'fencing')['armor'] == 2
    assert stance_bonuses(shadow, 'shadow')['agility'] == 3
    assert stance_bonuses(defensive, 'defensive')['armor'] == 3
    assert stance_bonuses(mirror, 'mirror')['agility'] == 2
    assert stance_bonuses(mirror, 'mirror')['armor'] == 2


def test_every_weapon_type_opens_two_stances():
    expected = {
        'sword': {'slashing', 'fencing'},
        'dagger': {'piercing', 'shadow'},
        'club': {'crushing', 'defensive'},
        'arcane': {'focused', 'mirror'},
    }
    for weapon_type, stance_keys in expected.items():
        weapons = [
            item for item in seed.ITEMS
            if item.get('type') == 'weapon' and item['effects'].get('weapon_type') == weapon_type
        ]
        assert weapons, weapon_type
        for weapon in weapons:
            assert set(weapon['effects']['stances']) == stance_keys
