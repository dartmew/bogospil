import random

from app.domain import combat
from app.domain.engine import (
    AttackResult, Combatant, PlayerStats, monster_to_combatant, player_to_combatant, roll_attack,
)
from app.domain.events import ALL_EVENTS, EventResult, ResearchEvent
from app.domain.monster import Archetype, generate_monster, generate_guardian, generate_mimic


def pick_event(rng: random.Random | None = None) -> ResearchEvent:
    rng = rng or random.Random()
    weights = [cls.weight for cls in ALL_EVENTS]
    event_cls = rng.choices(ALL_EVENTS, weights=weights, k=1)[0]
    return event_cls()


def start_battle(floor: int, archetypes: list[Archetype],
                 rng: random.Random | None = None) -> Combatant:
    rng = rng or random.Random()
    archetype = rng.choice(archetypes)
    return monster_to_combatant(generate_monster(archetype, floor))


def resolve_event(stats: PlayerStats, gold: int, event: ResearchEvent,
                  option_index: int = 0, rng: random.Random | None = None) -> tuple[EventResult, int, int]:
    rng = rng or random.Random()
    result = event.resolve(rng, gold=gold, option_index=option_index)
    hp_max = combat.max_hp(stats.endurance, stats.trauma_count, stats.hp_bonus_percent)
    new_gold = max(0, gold + result.gold_delta)
    new_hp = max(0, min(stats.hp + result.hp_delta, hp_max))
    return result, new_gold, new_hp


def player_attack(stats: PlayerStats, monster: Combatant,
                  rng: random.Random | None = None) -> tuple[AttackResult, int]:
    attacker = player_to_combatant(stats)
    result = roll_attack(attacker, monster, rng)
    return result, max(0, monster.hp - result.damage)


def player_skill_attack(stats: PlayerStats, monster: Combatant, effects: dict,
                        rng: random.Random | None = None) -> tuple[AttackResult, int]:
    attacker = player_to_combatant(stats)
    rng = rng or random.Random()

    if rng.random() >= combat.hit_chance(attacker.accuracy, monster.agility):
        return AttackResult(hit=False, damage=0, crit=False), monster.hp

    skill_mult = combat.skill_power_multiplier(stats.concentration)

    if 'damage' in effects:
        base = effects['damage'] * skill_mult
        crit = False
    else:
        mult = effects.get('damage_mult', 1)
        base = attacker.damage * mult * rng.uniform(0.85, 1.15) * skill_mult
        crit = rng.random() < combat.crit_chance(attacker.luck)
        if crit:
            base *= 1.5

    damage = combat.damage_after_mitigation(base, monster.armor, attacker.penetration)
    return AttackResult(hit=True, damage=round(damage), crit=crit), max(0, monster.hp - round(damage))


def monster_attack(stats: PlayerStats, monster: Combatant,
                   rng: random.Random | None = None) -> tuple[AttackResult, int]:
    defender = player_to_combatant(stats)
    result = roll_attack(monster, defender, rng)
    return result, max(0, stats.hp - result.damage)


def try_flee(stats: PlayerStats, monster: Combatant, rng: random.Random | None = None) -> bool:
    rng = rng or random.Random()
    player_c = player_to_combatant(stats)
    return rng.random() < combat.escape_chance(player_c.agility, monster.agility)


def start_guardian_battle(floor: int) -> Combatant:
    return monster_to_combatant(generate_guardian(floor))


def start_mimic_battle(floor: int) -> Combatant:
    return monster_to_combatant(generate_mimic(floor))


def try_sneak(stats: PlayerStats, monster: Combatant, rng: random.Random | None = None) -> bool:
    rng = rng or random.Random()
    player_c = player_to_combatant(stats)
    return rng.random() < combat.escape_chance(player_c.agility, monster.agility)


def action_delay(satiety: int) -> int:
    if satiety >= 60:
        return 2
    if satiety >= 30:
        return 5
    if satiety >= 1:
        return 25
    return 90


LOOT_TABLES = {
    'brute':   [('sword_t1', 30), ('sword_t2', 15), ('body_t1', 30), ('body_t2', 15), ('potion_hp', 10),
                ('beast_core', 10), ('herb_blood_root', 8), ('moon_dew', 4),
                ('book_strength_bonus', 5), ('book_toughness', 5)],
    'runner':  [('potion_hp', 30), ('perennial_seed', 40), ('beast_core', 15), ('sword_t1', 15),
                ('meat', 25), ('herb_spirit_grass', 10),
                ('book_agility_bonus', 5), ('book_luck_bonus', 5)],
    'shooter': [('beast_core', 30), ('potion_hp', 30), ('perennial_seed', 20), ('body_t1', 20),
                ('meat', 10), ('herb_moonflower', 10), ('moon_dew', 5),
                ('book_accuracy_bonus', 5), ('book_armor_bonus', 5)],
    'guardian': [('sword_t2', 25), ('body_t2', 25), ('potion_hp', 25), ('potion_hp_t2', 15), ('antidote', 10),
                 ('book_power_strike', 10), ('book_fireball', 10), ('book_quick_stab', 10)],
    'mimic':   [('potion_hp', 25), ('beast_core', 20), ('perennial_seed', 15), ('sword_t1', 12), ('body_t1', 12),
                ('herb_moonflower', 10), ('moon_dew', 6), ('book_toughness', 5), ('book_agility_bonus', 5)],
}

ITEM_TIERS = {
    'potion_hp': 1, 'antidote': 1, 'perennial_seed': 1, 'beast_core': 1, 'sword_t1': 1, 'body_t1': 1,
    'meat': 1, 'herb_spirit_grass': 1, 'herb_blood_root': 1, 'herb_moonflower': 1, 'moon_dew': 1,
    'sword_t2': 2, 'body_t2': 2, 'heavenly_core': 2, 'potion_hp_t2': 2,
}

LOOT_CHANCE = 0.4
GUARDIAN_BONUS_LOOT = 'heavenly_core'


def roll_loot(archetype_key: str, floor: int, guardian: bool = False, rng: random.Random | None = None) -> str | None:
    '''Выпадение лута по архетипу монстра. Возвращает item key или None.'''
    rng = rng or random.Random()
    chance = 1.0 if guardian else LOOT_CHANCE
    if rng.random() >= chance:
        return None
    table = LOOT_TABLES.get(archetype_key, [])
    pool = [(k, w) for (k, w) in table if ITEM_TIERS.get(k, 1) <= floor]
    if not pool:
        return None
    keys = [k for k, _ in pool]
    weights = [w for _, w in pool]
    return rng.choices(keys, weights=weights, k=1)[0]


GUARDIAN_BASE_CHANCE = 0.10
GUARDIAN_PITY_LIMIT = 15


def should_spawn_guardian(pity: int, frontier: bool, rng: random.Random | None = None) -> bool:
    '''Встретить ли Хранителя: только на переднем этаже; 10% или подкидка после 15.'''
    if not frontier:
        return False
    if pity >= GUARDIAN_PITY_LIMIT:
        return True
    rng = rng or random.Random()
    return rng.random() < GUARDIAN_BASE_CHANCE
