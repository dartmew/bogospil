import random
from dataclasses import dataclass

from app.domain import combat
from app.domain.monster import Monster


@dataclass
class Combatant:
    '''Боевая сторона (игрок или монстр) с унифицированными статами.'''
    name: str
    hp: int
    max_hp: int
    damage: float       # сила атаки (уже с оружием/модификаторами)
    accuracy: float
    agility: float
    armor: float
    penetration: float = 0.0
    luck: float = 0.0
    is_guardian: bool = False

    @property
    def is_alive(self) -> bool:
        return self.hp > 0


@dataclass
class PlayerStats:
    strength: int
    agility: int
    endurance: int
    luck: int
    accuracy: int
    hp: int
    trauma_count: int


@dataclass
class AttackResult:
    hit: bool
    damage: int
    crit: bool


def monster_to_combatant(monster: Monster) -> Combatant:
    return Combatant(
        name=monster.name,
        hp=monster.hp,
        max_hp=monster.max_hp,
        damage=monster.damage,
        accuracy=monster.accuracy,
        agility=monster.agility,
        armor=monster.armor,
        is_guardian=monster.is_guardian,
    )


def player_to_combatant(
    player: PlayerStats,
    weapon_damage: float = 0.0,
    weapon_penetration: float = 0.0,
    armor: float = 0.0,
) -> Combatant:
    '''Собирает боевые статы игрока из ORM + экипировки.'''
    hp_max = combat.max_hp(player.endurance, player.trauma_count)
    return Combatant(
        name='Игрок',
        hp=min(player.hp, hp_max),
        max_hp=hp_max,
        damage=combat.attack_power(player.strength, weapon_damage),
        accuracy=player.accuracy,
        agility=player.agility,
        armor=armor,
        penetration=weapon_penetration,
        luck=player.luck,
    )


def roll_attack(attacker: Combatant, defender: Combatant, rng: random.Random | None = None) -> AttackResult:
    '''Один удар атакующего по защитнику. rng впрыскивается для тестов.'''
    rng = rng or random.Random()

    if rng.random() >= combat.hit_chance(attacker.accuracy, defender.agility):
        return AttackResult(hit=False, damage=0, crit=False)

    base = attacker.damage * rng.uniform(0.85, 1.15)
    crit = rng.random() < combat.crit_chance(attacker.luck)
    if crit:
        base *= 1.5
    damage = combat.damage_after_mitigation(base, defender.armor, attacker.penetration)
    return AttackResult(hit=True, damage=round(damage), crit=crit)
