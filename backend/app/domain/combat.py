def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def hit_chance(accuracy: float, agility: float) -> float:
    '''Шанс попадания: clamp(0.75 + (Точность − Ловкость) × 0.02, 0.30, 0.95).'''
    return clamp(0.75 + (accuracy - agility) * 0.02, 0.30, 0.95)


def attack_power(strength: float, weapon_damage: float) -> float:
    '''Сила атаки: Сила × 2 + урон_оружия.'''
    return strength * 2 + weapon_damage


def spell_power(concentration: float) -> float:
    '''Сила заклинаний: 8 + Концентрация × 2.'''
    return 8 + concentration * 2


def agility_power(agility: float, weapon_damage: float) -> float:
    '''Сила ловкача: Ловкость × 2 + урон оружия.'''
    return agility * 2 + weapon_damage


def fortitude_power(hp_max: float, armor: float) -> float:
    '''Сила стойкости: 30% от max HP + броня × 2.'''
    return hp_max * 0.3 + armor * 2


def mitigation(armor: float, penetration: float) -> float:
    '''Снижение урона (0..1): эфф_броня / (эфф_броня + 100).'''
    effective_armor = max(0.0, armor - penetration)
    return effective_armor / (effective_armor + 100)


def damage_after_mitigation(attack: float, armor: float, penetration: float) -> float:
    '''Урон после брони: атака × (1 − снижение).'''
    return attack * (1 - mitigation(armor, penetration))


def crit_chance(luck: float) -> float:
    '''Шанс крита: 0.05 + Удача × 0.01.'''
    return 0.05 + luck * 0.01


def expected_crit_multiplier(luck: float, crit_multiplier: float = 1.5) -> float:
    '''Средний множитель урона с учётом крита: 1 + шанс_крита × (крит − 1).'''
    return 1 + crit_chance(luck) * (crit_multiplier - 1)


def escape_chance(player_agility: float, monster_agility: float) -> float:
    '''Шанс побега: clamp(0.5 + (Ловк_игрока − Ловк_монстра) × 0.02, 0.20, 0.80).'''
    return clamp(0.5 + (player_agility - monster_agility) * 0.02, 0.20, 0.80)


def max_hp(endurance: int, trauma_count: int = 0, hp_bonus_percent: float = 0.0) -> int:
    '''Макс HP: (20 + Выносливость × 5); каждая травма −5%, но не ниже 5% базы;
    hp_bonus_percent — пассивный бонус к HP.'''
    base = 20 + endurance * 5
    trauma_mult = max(0.05, 1.0 - trauma_count * 0.05)
    bonus_mult = 1 + hp_bonus_percent / 100
    return max(1, round(base * trauma_mult * bonus_mult))


def skill_power_multiplier(concentration: float) -> float:
    '''Множитель силы навыков: 1 + Концентрация × 0.01.'''
    return 1 + concentration * 0.01
