from app.application import progression
from app.application.combat_stats import passive_bonuses
from app.domain import game
from app.domain.engine import AttackResult, Combatant, PlayerStats
from app.domain.events import ALL_EVENTS, AttackEvent, ThiefEvent


class FixedRng:
    def __init__(self, *values):
        self.values = list(values)
        self.index = 0

    def random(self):
        value = self.values[self.index]
        self.index += 1
        return value

    def uniform(self, low, high):
        return low + (high - low) * self.random()


def make_stats(**overrides):
    values = dict(
        strength=5, agility=5, endurance=5, luck=5, accuracy=5, concentration=5,
        hp=45, trauma_count=0, weapon_damage=0, armor=0, penetration=0,
        hp_bonus_percent=0, crit_damage_bonus=0, passives={},
    )
    values.update(overrides)
    return PlayerStats(**values)


def make_monster(**overrides):
    values = dict(
        name='Цель', hp=500, max_hp=500, damage=10.0,
        accuracy=100.0, agility=5.0, armor=0.0, luck=0.0,
    )
    values.update(overrides)
    return Combatant(**values)


def skill_damage(stats, monster, effects):
    result, _ = game.player_skill_attack(stats, monster, effects, FixedRng(0.0, 0.5, 0.99))
    return result


def test_active_techs_use_their_own_power_source():
    stats = make_stats(weapon_damage=5, agility=8, concentration=10, armor=2)

    assert skill_damage(stats, make_monster(), {'power': 'attack', 'power_mult': 2.0}).damage == 30
    assert skill_damage(stats, make_monster(), {'power': 'spell', 'power_mult': 1.5}).damage == 42
    assert skill_damage(stats, make_monster(), {'power': 'agility', 'power_mult': 1.35}).damage == 28
    assert skill_damage(stats, make_monster(), {'power': 'fortitude', 'power_mult': 1.7}).damage == 30


def test_spell_success_uses_concentration_not_accuracy():
    monster = make_monster(agility=5)
    low_focus = make_stats(accuracy=100, concentration=0)
    high_focus = make_stats(accuracy=0, concentration=100)
    effects = {'power': 'spell', 'power_mult': 1.0}

    miss, _ = game.player_skill_attack(low_focus, monster, effects, FixedRng(0.9))
    hit, _ = game.player_skill_attack(high_focus, monster, effects, FixedRng(0.5, 0.5, 0.99))

    assert miss.hit is False
    assert hit.hit is True


def test_crosswind_ignores_half_armor():
    stats = make_stats(weapon_damage=5)
    monster = make_monster(armor=100)
    result = skill_damage(stats, monster, {
        'power': 'attack', 'power_mult': 1.35, 'armor_ignore_percent': 50,
    })
    assert result.damage == 14    # 20.25 × 100 / 150


def test_quick_stab_has_bonus_crit_chance():
    stats = make_stats(weapon_damage=5)
    result, _ = game.player_skill_attack(
        stats, make_monster(), {'power': 'agility', 'power_mult': 1.35, 'crit_chance_bonus': 10},
        FixedRng(0.0, 0.5, 0.15),   # 15% < 10% базовых + 10% навыка
    )
    assert result.crit is True
    assert result.damage == 30


def test_shadow_cut_has_burst_crit_and_ignores_half_armor():
    stats = make_stats(agility=10, weapon_damage=3)
    effects = {
        'power': 'agility', 'power_mult': 2.0, 'crit_chance_bonus': 15,
        'armor_ignore_percent': 50,
    }
    monster = make_monster(armor=100)
    plain, _ = game.player_skill_attack(stats, monster, effects, FixedRng(0.0, 0.5, 0.99))
    crit, _ = game.player_skill_attack(stats, monster, effects, FixedRng(0.0, 0.5, 0.15))
    assert plain.crit is False
    assert plain.damage == 31    # 23 × 2.0 × 100 / 150 (половина брони)
    assert crit.crit is True      # базовые 10% + 15 п.п. навыка > 15%
    assert crit.damage == 46


def test_weak_spot_increases_crit_damage():
    stats = make_stats(weapon_damage=6, crit_damage_bonus=0.25)
    result, _ = game.player_skill_attack(
        stats, make_monster(), {'power': 'attack', 'power_mult': 2.0},
        FixedRng(0.0, 0.5, 0.0),
    )
    assert result.crit is True
    assert result.damage == 56    # 32 × 1.75


def test_living_fire_boosts_spell_on_burning_target():
    stats = make_stats(concentration=10, passives={'burn_spell_bonus_percent': 20})
    monster = make_monster(burn_turns=2, burn_damage=5)
    result = skill_damage(stats, monster, {'power': 'spell', 'power_mult': 1.5})
    assert result.damage == 50    # 28 × 1.2 × 1.5


def test_ash_burst_gets_bonus_against_burning_target():
    stats = make_stats(concentration=10)
    effects = {'power': 'spell', 'power_mult': 2.0, 'burn_bonus_percent': 40}
    plain = skill_damage(stats, make_monster(), effects)
    burning = skill_damage(stats, make_monster(burn_turns=2, burn_damage=5), effects)
    assert plain.damage == 56
    assert burning.damage == 78    # 28 × 2.0 × 1.4


def test_burn_ticks_then_clears():
    monster = make_monster(hp=40, burn_turns=2, burn_damage=7)
    assert game.tick_burn(monster) == 7
    assert (monster.hp, monster.burn_turns, monster.burn_damage) == (33, 1, 7)
    assert game.tick_burn(monster) == 7
    assert (monster.hp, monster.burn_turns, monster.burn_damage) == (26, 0, 0)
    assert game.tick_burn(monster) == 0


def test_stone_stamina_reduces_damage_below_half_hp():
    plain = make_stats(hp=20)
    protected = make_stats(hp=20, passives={'low_hp_damage_reduction_percent': 20})
    hit_plain, _ = game.monster_attack(plain, make_monster(), FixedRng(0.0, 0.5, 0.99))
    hit_protected, _ = game.monster_attack(protected, make_monster(), FixedRng(0.0, 0.5, 0.99))
    assert hit_plain.damage == 10
    assert hit_protected.damage == 8


def test_smoke_trail_weakens_attacks_of_burning_enemy():
    monster = make_monster(burn_turns=2, burn_damage=5)
    plain, _ = game.monster_attack(make_stats(), monster, FixedRng(0.0, 0.5, 0.99))
    protected, _ = game.monster_attack(
        make_stats(passives={'burn_damage_reduction_percent': 20}), monster,
        FixedRng(0.0, 0.5, 0.99),
    )
    assert plain.damage == 10
    assert protected.damage == 8


def test_retaliation_returns_percent_and_requires_survival():
    stats = make_stats(passives={'retaliation_percent': 20})
    monster = make_monster(hp=100)
    reflected, countered = game.enemy_phase_passives(
        stats, monster, AttackResult(True, 8, False), player_hp=30,
    )
    assert (reflected, countered) == (2, 0)
    assert monster.hp == 98

    monster = make_monster(hp=100)
    assert game.enemy_phase_passives(stats, monster, AttackResult(True, 8, False), player_hp=0) == (0, 0)
    assert monster.hp == 100


def test_shadow_reply_counters_only_after_dodge():
    stats = make_stats(weapon_damage=5, passives={'dodge_counter_percent': 40})
    monster = make_monster(hp=100)
    reflected, countered = game.enemy_phase_passives(
        stats, monster, AttackResult(False, 0, False), player_hp=30,
    )
    assert (reflected, countered) == (0, 6)    # 40% от силы ловкача: (5×2 + 5) × 0.4
    assert monster.hp == 94

    monster = make_monster(hp=100)
    assert game.enemy_phase_passives(stats, monster, AttackResult(True, 8, False), player_hp=30) == (0, 0)
    assert monster.hp == 100


class OneValueRng:
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value


def test_rest_ambush_chance_is_twenty_percent():
    assert progression.REST_AMBUSH_CHANCE == 0.20
    assert progression.roll_rest_ambush(OneValueRng(0.19)) is True
    assert progression.roll_rest_ambush(OneValueRng(0.20)) is False


def test_purse_guard_blocks_thief_gold_loss():
    event = ThiefEvent()
    result, gold, _ = game.resolve_event(make_stats(), 100, event, rng=OneValueRng(0.6))
    assert result.gold_delta == -10 and gold == 90

    guarded = make_stats(passives={'purse_guard': 1})
    result, gold, _ = game.resolve_event(guarded, 100, event, rng=OneValueRng(0.6))
    assert result.gold_delta == 0 and gold == 100
    assert 'оберег' in result.text.lower()


class WeightRecorder:
    def __init__(self):
        self.weights = None

    def choices(self, population, weights=None, k=1):
        self.weights = weights
        return [AttackEvent]


def test_bully_raises_only_attack_event_weight():
    rng = WeightRecorder()
    game.pick_event(rng, encounter_bonus_percent=25)
    attack_index = ALL_EVENTS.index(AttackEvent)
    assert rng.weights[attack_index] == 25 * 1.25
    assert rng.weights[ALL_EVENTS.index(ThiefEvent)] == 15


def test_passive_bonuses_collects_new_triggers():
    bonuses = passive_bonuses([
        {'purse_guard': 1},
        {'encounter_bonus_percent': 25},
        {'burn_spell_bonus_percent': 20, 'burn_damage_reduction_percent': 20},
        {'crit_damage_bonus': 0.25, 'dodge_counter_percent': 40},
        {'retaliation_percent': 20, 'low_hp_damage_reduction_percent': 20},
        {'quiet_rest': 1},
    ])
    assert bonuses['purse_guard'] == 1
    assert bonuses['encounter_bonus_percent'] == 25
    assert bonuses['burn_spell_bonus_percent'] == 20
    assert bonuses['burn_damage_reduction_percent'] == 20
    assert bonuses['crit_damage_bonus'] == 0.25
    assert bonuses['dodge_counter_percent'] == 40
    assert bonuses['retaliation_percent'] == 20
    assert bonuses['low_hp_damage_reduction_percent'] == 20
    assert bonuses['quiet_rest'] == 1
