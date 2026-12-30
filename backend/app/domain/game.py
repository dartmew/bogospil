import random
from typing import NamedTuple

from app.domain import combat
from app.domain.engine import (
    AttackResult, Combatant, PlayerStats, monster_to_combatant, player_to_combatant, roll_attack,
)
from app.domain.events import ALL_EVENTS, EventResult, ResearchEvent, ThiefEvent
from app.domain.monster import Archetype, generate_monster, generate_guardian, generate_mimic


class MonsterAbility(NamedTuple):
    name: str
    damage_mult: float
    cooldown: int


MONSTER_ABILITIES = {
    'brute': MonsterAbility('Обвал', 1.8, 3),
    'runner': MonsterAbility('Кровавый рывок', 1.5, 2),
    'shooter': MonsterAbility('Морок', 1.4, 3),
    'guardian': MonsterAbility('Кара небес', 1.8, 3),
    'mimic': MonsterAbility('Ложный блеск', 1.5, 3),
}


def monster_ability(monster: Combatant) -> MonsterAbility | None:
    return MONSTER_ABILITIES.get(monster.archetype_key)


def pick_event(rng: random.Random | None = None, encounter_bonus_percent: float = 0) -> ResearchEvent:
    '''Случайное событие исследования. Забияка повышает вес события-встречи.'''
    rng = rng or random.Random()
    weights = [
        cls.weight * (1 + encounter_bonus_percent / 100) if cls.key == 'attack' else cls.weight
        for cls in ALL_EVENTS
    ]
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
    if isinstance(event, ThiefEvent) and result.gold_delta < 0 and (stats.passives or {}).get('purse_guard'):
        result = EventResult(text='Зверёк попытался срезать кошель, но оберег удержал его на месте. Золото цело.')
    hp_max = combat.max_hp(stats.endurance, stats.trauma_count, stats.hp_bonus_percent)
    new_gold = max(0, gold + result.gold_delta)
    new_hp = max(0, min(stats.hp + result.hp_delta, hp_max))
    return result, new_gold, new_hp


def player_attack(stats: PlayerStats, monster: Combatant,
                  rng: random.Random | None = None) -> tuple[AttackResult, int]:
    attacker = player_to_combatant(stats)
    result = roll_attack(attacker, monster, rng)
    if result.hit:
        result.damage = max(0, round(result.damage * outgoing_damage_multiplier(stats, physical=True)))
    return result, max(0, monster.hp - result.damage)


def outgoing_damage_multiplier(stats: PlayerStats, *, physical: bool = False,
                               spell: bool = False, skill: bool = False) -> float:
    '''Множители cultivate-техник: общий, физический/магический и техник.'''
    p = stats.passives or {}
    mult = 1 + float(p.get('all_damage_percent', 0)) / 100
    if physical:
        mult *= 1 + float(p.get('physical_damage_percent', 0)) / 100
    if spell:
        mult *= 1 + float(p.get('spell_damage_percent', 0)) / 100
    if skill:
        mult *= 1 + float(p.get('skill_damage_percent', 0)) / 100
    return max(0.0, mult)


def player_skill_attack(stats: PlayerStats, monster: Combatant, effects: dict,
                        rng: random.Random | None = None) -> tuple[AttackResult, int]:
    attacker = player_to_combatant(stats)
    rng = rng or random.Random()

    # Магические техники проводятся Концентрацией, оружейные — Точностью.
    hit_stat = stats.concentration if effects.get('power') == 'spell' else attacker.accuracy
    if rng.random() >= combat.hit_chance(hit_stat, monster.agility):
        return AttackResult(hit=False, damage=0, crit=False), monster.hp

    if 'power' not in effects:
        # Совместимость со старыми/тестовыми эффектами: плоский урон и множитель атаки.
        skill_mult = combat.skill_power_multiplier(stats.concentration)
        if 'damage' in effects:
            base = effects['damage'] * skill_mult
            crit = False
        else:
            mult = effects.get('damage_mult', 1)
            base = attacker.damage * mult * rng.uniform(0.85, 1.15) * skill_mult
            crit = rng.random() < combat.crit_chance(attacker.luck)
            if crit:
                base *= attacker.crit_multiplier
        damage = round(combat.damage_after_mitigation(base, monster.armor, attacker.penetration))
        return AttackResult(hit=True, damage=damage, crit=crit), max(0, monster.hp - damage)

    power = effects['power']
    p = stats.passives or {}
    if power == 'attack':
        base = combat.attack_power(stats.strength, stats.weapon_damage)
    elif power == 'spell':
        base = combat.spell_power(stats.concentration)
        if monster.burn_turns > 0:
            base *= 1 + p.get('burn_spell_bonus_percent', 0) / 100
    elif power == 'agility':
        base = combat.agility_power(stats.agility, stats.weapon_damage)
    elif power == 'fortitude':
        hp_max = combat.max_hp(stats.endurance, stats.trauma_count, stats.hp_bonus_percent)
        base = combat.fortitude_power(hp_max, stats.armor)
    else:
        raise ValueError(f'Неизвестный источник силы техники: {power}')

    base *= effects.get('power_mult', 1.0) * rng.uniform(0.85, 1.15)
    if monster.burn_turns > 0 and effects.get('burn_bonus_percent'):
        base *= 1 + float(effects['burn_bonus_percent']) / 100
    base *= outgoing_damage_multiplier(stats, skill=True, spell=(power == 'spell'), physical=(power != 'spell'))
    crit_chance = (
        combat.crit_chance(attacker.luck)
        + attacker.crit_chance_bonus
        + effects.get('crit_chance_bonus', 0) / 100
    )
    crit = rng.random() < min(0.95, crit_chance)
    if crit:
        base *= attacker.crit_multiplier

    armor = monster.armor * (1 - effects.get('armor_ignore_percent', 0) / 100)
    damage = round(combat.damage_after_mitigation(base, armor, attacker.penetration))
    return AttackResult(hit=True, damage=damage, crit=crit), max(0, monster.hp - damage)


def monster_attack(stats: PlayerStats, monster: Combatant,
                   rng: random.Random | None = None) -> tuple[AttackResult, int]:
    defender = player_to_combatant(stats)
    result = roll_attack(monster, defender, rng)
    if result.hit:
        p = stats.passives or {}
        damage = result.damage
        if monster.burn_turns > 0:
            damage *= 1 - p.get('burn_damage_reduction_percent', 0) / 100
        hp_max = combat.max_hp(stats.endurance, stats.trauma_count, stats.hp_bonus_percent)
        if stats.hp * 2 < hp_max:
            damage *= 1 - p.get('low_hp_damage_reduction_percent', 0) / 100
        damage *= 1 + float(p.get('damage_taken_percent', 0)) / 100
        result = AttackResult(hit=True, damage=round(damage), crit=result.crit)
    return result, max(0, stats.hp - result.damage)


def tick_burn(monster: Combatant) -> int:
    '''Сжечь один заряд горения; вернуть нанесённый урон.'''
    if monster.burn_turns <= 0 or monster.burn_damage <= 0:
        return 0
    damage = min(monster.hp, monster.burn_damage)
    monster.hp -= damage
    monster.burn_turns -= 1
    if monster.burn_turns <= 0:
        monster.burn_damage = 0
    return damage


def enemy_phase_passives(stats: PlayerStats, monster: Combatant,
                         enemy_hit: AttackResult, player_hp: int) -> tuple[int, int]:
    '''Ответная тяжесть/Ответ из тени. Возвращает (отражено, контрудар).'''
    if player_hp <= 0 or monster.hp <= 0:
        return 0, 0
    p = stats.passives or {}
    reflected = countered = 0
    outgoing = outgoing_damage_multiplier(stats, physical=True)
    if enemy_hit.hit and p.get('retaliation_percent'):
        reflected = round(enemy_hit.damage * p['retaliation_percent'] / 100 * outgoing)
        monster.hp = max(0, monster.hp - reflected)
    elif not enemy_hit.hit and not enemy_hit.blocked and p.get('dodge_counter_percent'):
        base = combat.agility_power(stats.agility, stats.weapon_damage) * p['dodge_counter_percent'] / 100
        countered = round(combat.damage_after_mitigation(base, monster.armor, stats.penetration) * outgoing)
        monster.hp = max(0, monster.hp - countered)
    return reflected, countered


def try_flee(stats: PlayerStats, monster: Combatant, rng: random.Random | None = None) -> bool:
    rng = rng or random.Random()
    player_c = player_to_combatant(stats)
    chance = combat.escape_chance(player_c.agility, monster.agility)
    chance += float((stats.passives or {}).get('escape_chance_bonus', 0)) / 100
    return rng.random() < combat.clamp(chance, 0.20, 0.80)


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


BEAST_CORE_FLOOR_STEP = 10


def beast_core_reward(floor: int) -> int:
    '''Гарантированные Ядра зверя за победу: 1 плюс ещё 1 за каждые 10 этажей.'''
    return 1 + max(0, floor) // BEAST_CORE_FLOOR_STEP


LOOT_TABLES = {
    'brute':   [('sword_t1', 30), ('sword_t2', 15), ('body_t1', 30), ('body_t2', 15), ('potion_hp', 10),
                ('beast_core', 10), ('herb_blood_root', 8), ('moon_dew', 4),
                ('book_toughness', 5), ('book_retaliation', 5),
                ('club_t1', 15), ('greatsword_t1', 8), ('seal_guard', 8)],
    'runner':  [('potion_hp', 30), ('perennial_seed', 40), ('beast_core', 15), ('sword_t1', 15),
                ('meat', 25), ('herb_spirit_grass', 10),
                ('book_shadow_reply', 5), ('book_weak_spot', 5), ('dagger_t1', 20)],
    'shooter': [('beast_core', 30), ('potion_hp', 30), ('perennial_seed', 20), ('body_t1', 20),
                ('meat', 10), ('herb_moonflower', 10), ('moon_dew', 5),
                ('book_living_fire', 5), ('book_smoke_trail', 5),
                ('arcane_t1', 15), ('seal_silence', 8)],
    'guardian': [('sword_t2', 25), ('body_t2', 25), ('potion_hp', 25), ('potion_hp_t2', 15), ('antidote', 10),
                 ('book_power_strike', 10), ('book_fireball', 10), ('book_quick_stab', 10)],
    'mimic':   [('potion_hp', 25), ('beast_core', 20), ('perennial_seed', 15), ('sword_t1', 12), ('body_t1', 12),
                ('herb_moonflower', 10), ('moon_dew', 6), ('book_toughness', 5), ('book_shadow_reply', 5)],
}

ITEM_TIERS = {
    'potion_hp': 1, 'antidote': 1, 'perennial_seed': 1, 'beast_core': 1, 'sword_t1': 1, 'body_t1': 1,
    'dagger_t1': 1, 'club_t1': 1, 'greatsword_t1': 1, 'arcane_t1': 1, 'seal_guard': 1, 'seal_silence': 1,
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
