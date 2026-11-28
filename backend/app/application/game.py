import random

from app.domain.events import ALL_EVENTS, ResearchEvent, EventResult
from app.domain import combat
from app.domain.engine import AttackResult, Combatant, player_to_combatant, roll_attack, monster_to_combatant
from app.domain.monster import generate_monster
from app.infrastructure.models import Player, Archetype


def pick_event(rng: random.Random | None = None) -> ResearchEvent:
    '''Случайно выбирает событие «Исследовать» c учетом весов'''
    rng = rng or random.Random()
    weights = [cls.weight for cls in ALL_EVENTS]
    event_cls = rng.choices(ALL_EVENTS, weights=weights, k=1)[0]
    return event_cls()


def player_attack(player: Player, monster: Combatant, rng: random.Random | None = None) -> AttackResult:
    '''Игрок бьёт монстра; HP монстра обновляется.'''
    attacker = player_to_combatant(player)
    result = roll_attack(attacker, monster, rng)
    monster.hp = max(0, monster.hp - result.damage)
    return result


def monster_attack(player: Player, monster: Combatant, rng: random.Random | None = None) -> AttackResult:
    '''Монстр бьёт игрока; HP игрока обновляется.'''
    defender = player_to_combatant(player)
    result = roll_attack(monster, defender, rng)
    player.hp = max(0, player.hp - result.damage)
    return result


def try_flee(player: Player, monster: Combatant, rng: random.Random | None = None) -> bool:
    '''Попытка побега. True — удалось сбежать.'''
    rng = rng or random.Random()
    player_c = player_to_combatant(player)
    return rng.random() < combat.escape_chance(player_c.agility, monster.agility)


def resolve_event(player: Player, event: ResearchEvent, option_index: int = 0,
                  rng: random.Random | None = None) -> EventResult:
    '''Применяет исход события к игроку (золото/HP) и возвращает результат.'''
    rng = rng or random.Random()
    result = event.resolve(rng, gold=player.gold, option_index=option_index)
    hp_max = combat.max_hp(player.endurance, player.trauma_count)
    player.gold = max(0, player.gold + result.gold_delta)
    player.hp = max(0, min(player.hp + result.hp_delta, hp_max))
    return result


def start_battle(player: Player, archetypes: list[Archetype],
                 rng: random.Random | None = None) -> Combatant:
    '''Генерирует монстра для боя (вызывается после нажатия «В бой»).'''
    rng = rng or random.Random()
    archetype = rng.choice(archetypes)
    m = generate_monster(archetype, player.current_floor)
    return monster_to_combatant(m)
