import pytest

from app.application.combat_stats import equipment_bonuses, passive_bonuses
from app.application.cultivation import CULTIVATION_PRICES, training_growth_multiplier
from app.domain import game
from app.domain.engine import Combatant, PlayerStats
from app.seed import ITEMS


CULTIVATION = {row['key']: row for row in ITEMS if row['type'] == 'cultivation_technique'}


class SeqRng:
    def __init__(self, random_values):
        self._random_values = iter(random_values)

    def random(self):
        return next(self._random_values)

    def uniform(self, low, high):
        return 1.0


def _stats(**passives):
    return PlayerStats(
        strength=20, agility=5, endurance=5, luck=5, accuracy=5, concentration=5,
        hp=45, trauma_count=0, passives=passives,
    )


def test_five_cultivation_techniques_have_tradeoff_growth():
    assert set(CULTIVATION) == set(CULTIVATION_PRICES)
    assert len(CULTIVATION) == 5
    for item in CULTIVATION.values():
        growth = item['effects']['growth']
        assert any(multiplier > 1 for multiplier in growth.values())
        assert any(multiplier < 1 for multiplier in growth.values())


def test_training_growth_multiplier_reads_only_trained_stat():
    effects = CULTIVATION['cult_heavenly_blade']['effects']
    assert training_growth_multiplier(effects, 'strength') == 1.25
    assert training_growth_multiplier(effects, 'concentration') == 0.80
    assert training_growth_multiplier(effects, 'luck') == 1.0
    assert training_growth_multiplier(None, 'agility') == 1.0


def test_qi_circulation_boosts_two_growths_and_slows_two():
    growth = CULTIVATION['cult_qi_circulation']['effects']['growth']
    assert growth == {'agility': 1.15, 'concentration': 1.15, 'strength': 0.85, 'endurance': 0.85}


def test_cultivation_modifiers_are_aggregated_without_equipment_double_count():
    effects = CULTIVATION['cult_immovable_rock']['effects']
    bonuses = passive_bonuses([effects])
    assert bonuses['armor_percent'] == 15
    assert bonuses['damage_taken_percent'] == -10
    assert bonuses['all_damage_percent'] == -15
    assert bonuses['agility'] == -2

    rows = [(type('Slot', (), {'slot': 'cultivation_technique'})(), type('Item', (), {'effects': effects})())]
    equipment = equipment_bonuses(rows)
    assert equipment['armor'] == 0
    assert equipment['accuracy_bonus'] == 0


def test_physical_damage_modifier_increases_attack_damage():
    monster = Combatant(name='цель', hp=500, max_hp=500, damage=0, accuracy=0, agility=0, armor=0)
    baseline, _ = game.player_attack(_stats(), monster, SeqRng([0.0, 0.99]))
    boosted, _ = game.player_attack(_stats(physical_damage_percent=50), monster, SeqRng([0.0, 0.99]))
    assert baseline.damage == 40
    assert boosted.damage == 60


def test_damage_taken_modifier_reduces_incoming_damage():
    monster = Combatant(name='цель', hp=500, max_hp=500, damage=100, accuracy=100, agility=0, armor=0)
    baseline, _ = game.monster_attack(_stats(), monster, SeqRng([0.0, 0.99]))
    reduced, _ = game.monster_attack(_stats(damage_taken_percent=-10), monster, SeqRng([0.0, 0.99]))
    assert baseline.damage == 100
    assert reduced.damage == 90


def test_crit_chance_bonus_changes_critical_threshold():
    monster = Combatant(name='цель', hp=500, max_hp=500, damage=0, accuracy=0, agility=0, armor=0)
    baseline, _ = game.player_attack(_stats(), monster, SeqRng([0.0, 0.12]))
    boosted, _ = game.player_attack(_stats(crit_chance_bonus=5), monster, SeqRng([0.0, 0.12]))
    assert baseline.crit is False
    assert boosted.crit is True


def test_escape_chance_bonus_changes_flee_roll():
    monster = Combatant(name='цель', hp=500, max_hp=500, damage=0, accuracy=0, agility=5, armor=0)
    baseline = game.try_flee(_stats(), monster, SeqRng([0.55]))
    boosted = game.try_flee(_stats(escape_chance_bonus=10), monster, SeqRng([0.55]))
    assert baseline is False
    assert boosted is True


def test_outgoing_multipliers_are_multiplicative():
    stats = _stats(all_damage_percent=-15, skill_damage_percent=-15, spell_damage_percent=20)
    multiplier = game.outgoing_damage_multiplier(stats, skill=True, spell=True)
    assert multiplier == pytest.approx(0.85 * 0.85 * 1.20)
