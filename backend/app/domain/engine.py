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

    @property
    def is_alive(self) -> bool:
        return self.hp > 0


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
    )


def roll_attack(attacker: Combatant, defender: Combatant, rng: random.Random | None = None) -> AttackResult:
    '''Один удар атакующего по защитнику. rng впрыскивается для тестов.'''
    rng = rng or random.Random()

    if rng.random() >= combat.hit_chance(attacker.accuracy, defender.agility):
        return AttackResult(hit=False, damage=0, crit=False)

    base = attacker.damage * rng.uniform(0.85, 1.15)          # разброс 0.85–1.15
    crit = rng.random() < combat.crit_chance(attacker.luck)    # крит
    if crit:
        base *= 1.5
    damage = combat.damage_after_mitigation(base, defender.armor, attacker.penetration)
    return AttackResult(hit=True, damage=round(damage), crit=crit)