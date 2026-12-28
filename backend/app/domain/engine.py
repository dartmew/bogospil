import random
from dataclasses import dataclass, field

from app.domain import combat
from app.domain.monster import Monster


@dataclass
class Combatant:
    '''Боевая сторона (игрок или монстр) с унифицированными статами.'''
    name: str
    hp: int
    max_hp: int
    damage: float
    accuracy: float
    agility: float
    armor: float
    penetration: float = 0.0
    luck: float = 0.0
    crit_chance_bonus: float = 0.0
    crit_multiplier: float = 1.5
    burn_turns: int = 0
    burn_damage: int = 0
    is_guardian: bool = False
    archetype_key: str = ''
    ability_cooldown: int = 0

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
    concentration: int
    hp: int
    trauma_count: int
    weapon_damage: float = 0.0
    armor: float = 0.0
    penetration: float = 0.0
    hp_bonus_percent: float = 0.0
    crit_damage_bonus: float = 0.0
    passives: dict = field(default_factory=dict)


@dataclass
class AttackResult:
    hit: bool
    damage: int
    crit: bool
    blocked: bool = False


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
        archetype_key=monster.archetype_key,
    )


def player_to_combatant(player: PlayerStats) -> Combatant:
    hp_max = combat.max_hp(player.endurance, player.trauma_count, player.hp_bonus_percent)
    return Combatant(
        name='Игрок',
        hp=min(player.hp, hp_max),
        max_hp=hp_max,
        damage=combat.attack_power(player.strength, player.weapon_damage),
        accuracy=player.accuracy,
        agility=player.agility,
        armor=player.armor,
        penetration=player.penetration,
        luck=player.luck,
        crit_chance_bonus=(player.passives or {}).get('crit_chance_bonus', 0) / 100,
        crit_multiplier=1.5 + player.crit_damage_bonus,
    )


def roll_attack(attacker: Combatant, defender: Combatant, rng: random.Random | None = None) -> AttackResult:
    '''Один удар атакующего по защитнику. rng впрыскивается для тестов.'''
    rng = rng or random.Random()

    if rng.random() >= combat.hit_chance(attacker.accuracy, defender.agility):
        return AttackResult(hit=False, damage=0, crit=False)

    base = attacker.damage * rng.uniform(0.85, 1.15)
    crit = rng.random() < min(0.95, combat.crit_chance(attacker.luck) + attacker.crit_chance_bonus)
    if crit:
        base *= attacker.crit_multiplier
    damage = combat.damage_after_mitigation(base, defender.armor, attacker.penetration)
    return AttackResult(hit=True, damage=round(damage), crit=crit)
