from dataclasses import dataclass


@dataclass
class Archetype:
    key: str
    name: str
    hp_mod: float
    damage_mod: float
    armor_mod: float
    agility_mod: float
    accuracy_mod: float


@dataclass
class Monster:
    name: str
    floor: int
    hp: int
    max_hp: int
    damage: float
    armor: float
    agility: float
    accuracy: float
    is_guardian: bool = False
    archetype_key: str = ''


def generate_monster(archetype: Archetype, floor: int) -> Monster:
    hp = int(30 * (1 + floor * 0.15) * archetype.hp_mod)
    damage = 5.5 * (1 + floor * 0.12) * archetype.damage_mod
    armor = (2 + 1.5 * floor) * archetype.armor_mod
    stats = 5 + floor * 0.1
    return Monster(
        name=archetype.name,
        floor=floor,
        hp=hp,
        max_hp=hp,
        damage=damage,
        armor=armor,
        agility=stats * archetype.agility_mod,
        accuracy=stats * archetype.accuracy_mod,
        archetype_key=archetype.key,
    )


def generate_guardian(floor: int) -> Monster:
    '''Хранитель этажа (босс): ×2 HP, ×1.3 статы (по 02-Баланс).'''
    hp = int(30 * (1 + floor * 0.15) * 2)
    damage = 5.5 * (1 + floor * 0.12)
    armor = 2 + 1.5 * floor
    stats = (5 + floor * 0.1) * 1.3
    return Monster(
        name=f'Хранитель этажа {floor}',
        floor=floor,
        hp=hp,
        max_hp=hp,
        damage=damage,
        armor=armor,
        agility=stats,
        accuracy=stats,
        is_guardian=True,
        archetype_key='guardian',
    )