import random

from app.domain import combat
from app.domain.engine import (
    AttackResult, Combatant, PlayerStats, monster_to_combatant, player_to_combatant, roll_attack,
)
from app.domain.events import ALL_EVENTS, EventResult, ResearchEvent
from app.domain.monster import Archetype, generate_monster, generate_guardian


def pick_event(rng: random.Random | None = None) -> ResearchEvent:
    '''Случайно выбирает событие «Исследовать» с учётом весов.'''
    rng = rng or random.Random()
    weights = [cls.weight for cls in ALL_EVENTS]
    event_cls = rng.choices(ALL_EVENTS, weights=weights, k=1)[0]
    return event_cls()


def start_battle(floor: int, archetypes: list[Archetype],
                 rng: random.Random | None = None) -> Combatant:
    '''Генерирует монстра для боя.'''
    rng = rng or random.Random()
    archetype = rng.choice(archetypes)
    return monster_to_combatant(generate_monster(archetype, floor))


def resolve_event(stats: PlayerStats, gold: int, event: ResearchEvent,
                  option_index: int = 0, rng: random.Random | None = None) -> tuple[EventResult, int, int]:
    '''Вычисляет исход события. Возвращает (result, new_gold, new_hp).'''
    rng = rng or random.Random()
    result = event.resolve(rng, gold=gold, option_index=option_index)
    hp_max = combat.max_hp(stats.endurance, stats.trauma_count)
    new_gold = max(0, gold + result.gold_delta)
    new_hp = max(0, min(stats.hp + result.hp_delta, hp_max))
    return result, new_gold, new_hp


def player_attack(stats: PlayerStats, monster: Combatant,
                  rng: random.Random | None = None) -> tuple[AttackResult, int]:
    '''Игрок атакует. Возвращает (result, new_monster_hp).'''
    attacker = player_to_combatant(stats)
    result = roll_attack(attacker, monster, rng)
    return result, max(0, monster.hp - result.damage)


def player_skill_attack(stats: PlayerStats, monster: Combatant, effects: dict,
                        rng: random.Random | None = None) -> tuple[AttackResult, int]:
    '''Игрок использует активный навык. Возвращает (result, new_monster_hp).'''
    attacker = player_to_combatant(stats)
    rng = rng or random.Random()

    if rng.random() >= combat.hit_chance(attacker.accuracy, monster.agility):
        return AttackResult(hit=False, damage=0, crit=False), monster.hp

    if 'damage' in effects:
        base = effects['damage']
        crit = False
    else:
        mult = effects.get('damage_mult', 1)
        base = attacker.damage * mult * rng.uniform(0.85, 1.15)
        crit = rng.random() < combat.crit_chance(attacker.luck)
        if crit:
            base *= 1.5

    damage = combat.damage_after_mitigation(base, monster.armor, attacker.penetration)
    return AttackResult(hit=True, damage=round(damage), crit=crit), max(0, monster.hp - round(damage))


def monster_attack(stats: PlayerStats, monster: Combatant,
                   rng: random.Random | None = None) -> tuple[AttackResult, int]:
    '''Монстр атакует. Возвращает (result, new_player_hp).'''
    defender = player_to_combatant(stats)
    result = roll_attack(monster, defender, rng)
    return result, max(0, stats.hp - result.damage)


def try_flee(stats: PlayerStats, monster: Combatant, rng: random.Random | None = None) -> bool:
    '''Попытка побега. True — удалось сбежать.'''
    rng = rng or random.Random()
    player_c = player_to_combatant(stats)
    return rng.random() < combat.escape_chance(player_c.agility, monster.agility)


def start_guardian_battle(floor: int) -> Combatant:
    '''Генерирует Хранителя этажа для боя.'''
    return monster_to_combatant(generate_guardian(floor))


def try_sneak(stats: PlayerStats, monster: Combatant, rng: random.Random | None = None) -> bool:
    '''Прокрасться мимо врага. True — удалось.'''
    rng = rng or random.Random()
    player_c = player_to_combatant(stats)
    return rng.random() < combat.sneak_chance(player_c.agility, monster.agility)


def action_delay(satiety: int) -> int:
    '''Задержка действия по сытости (секунды).'''
    if satiety >= 60:
        return 2
    if satiety >= 30:
        return 5
    if satiety >= 1:
        return 25
    return 90
