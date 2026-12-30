from app.domain import game
from app.domain.engine import PlayerStats, monster_to_combatant, Combatant
from app.domain.events import AttackEvent, ChestEvent, LabyrinthEvent, ThiefEvent
from app.domain.monster import Archetype, Monster


class FakeRng:
    '''random/uniform берут значения из очереди; choices/choice — заданный результат.'''
    def __init__(self, *values, chosen=None):
        self.values = list(values)
        self.i = 0
        self.chosen = chosen

    def random(self):
        v = self.values[self.i]
        self.i += 1
        return v

    def uniform(self, a, b):
        v = self.values[self.i]
        self.i += 1
        return a + v * (b - a)

    def choices(self, population, weights=None, k=1):
        return [self.chosen or population[0]]

    def choice(self, seq):
        return seq[0]


def make_stats() -> PlayerStats:
    return PlayerStats(strength=5, agility=5, endurance=5, luck=5,
                       accuracy=5, concentration=5, hp=45, trauma_count=0)


def make_monster():
    m = Monster(name='Каменный страж', floor=1, hp=40, max_hp=40, damage=6.0,
                armor=3.0, agility=5.0, accuracy=5.0)
    return monster_to_combatant(m)


def make_archetype() -> Archetype:
    return Archetype(key='brute', name='Каменный страж', hp_mod=1.5, damage_mod=1.3,
                     armor_mod=1.5, agility_mod=0.6, accuracy_mod=1.0)


def test_pick_event():
    event = game.pick_event(FakeRng(chosen=AttackEvent))
    assert isinstance(event, AttackEvent)


def test_player_attack_deals_damage():
    stats, monster = make_stats(), make_monster()
    result, new_hp = game.player_attack(stats, monster, FakeRng(0.0, 0.5, 0.9))
    assert result.hit is True
    assert new_hp < 40


def test_monster_attack_deals_damage():
    stats, monster = make_stats(), make_monster()
    result, new_hp = game.monster_attack(stats, monster, FakeRng(0.0, 0.5, 0.9))
    assert result.hit is True
    assert new_hp < 45


def test_try_flee_success():
    stats, monster = make_stats(), make_monster()
    assert game.try_flee(stats, monster, FakeRng(0.0)) is True


def test_resolve_chest_found():
    stats = make_stats()          # gold=0
    event = ChestEvent()
    rng = FakeRng(0.99, 0.0, 0.5)  # не мимик; 0.0 < 0.5 → нашёл
    result, new_gold, new_hp = game.resolve_event(stats, 0, event, rng=rng)
    assert result.gold_delta > 0
    assert new_gold == result.gold_delta


def test_resolve_chest_mimic_starts_battle():
    stats = make_stats()
    event = ChestEvent()
    result, new_gold, new_hp = game.resolve_event(stats, 100, event, rng=FakeRng(0.0))
    assert result.start_battle is True
    assert result.battle_monster == 'mimic'
    assert 'мимик' in result.text.lower()
    assert new_gold == 100
    assert new_hp == stats.hp


def test_resolve_chest_empty():
    stats = make_stats()
    event = ChestEvent()
    rng = FakeRng(0.99, 0.9)       # не мимик; 0.9 >= 0.5 → пустой
    result, new_gold, new_hp = game.resolve_event(stats, 0, event, rng=rng)
    assert result.gold_delta == 0
    assert result.start_battle is False
    assert result.battle_monster is None
    assert new_gold == 0


def test_resolve_thief_steals():
    stats = make_stats()
    event = ThiefEvent()
    rng = FakeRng(0.9)            # 0.9 >= 0.5 → украл 10%
    result, new_gold, new_hp = game.resolve_event(stats, 100, event, option_index=0, rng=rng)
    assert result.gold_delta == -10
    assert new_gold == 90


def test_resolve_labyrinth_trap():
    stats = make_stats()          # hp=45
    event = LabyrinthEvent()
    rng = FakeRng(0.99)           # ловушка
    result, new_gold, new_hp = game.resolve_event(stats, 0, event, option_index=0, rng=rng)
    assert result.hp_delta == -10
    assert new_hp == 35


def test_start_battle_generates_monster():
    archetype = make_archetype()
    monster = game.start_battle(1, [archetype], FakeRng())
    assert monster.name == 'Каменный страж'
    assert monster.hp > 0
    assert monster.max_hp == monster.hp


def test_start_guardian_battle():
    monster = game.start_guardian_battle(1)
    assert monster.is_guardian is True
    assert monster.hp > 0
    assert monster.name.startswith('Хранитель')


def test_start_mimic_battle():
    monster = game.start_mimic_battle(1)
    assert monster.name == 'Мимик'
    assert monster.archetype_key == 'mimic'
    assert monster.is_guardian is False
    assert monster.hp > 0


def test_try_sneak_success():
    stats, monster = make_stats(), make_monster()
    assert game.try_sneak(stats, monster, FakeRng(0.0)) is True


def test_player_skill_attack_applies_concentration():
    stats = PlayerStats(strength=5, agility=5, endurance=5, luck=5,
                        accuracy=100, concentration=100, hp=45, trauma_count=0)
    monster = Combatant(name='Моб', hp=50, max_hp=50, damage=5.0,
                        accuracy=5.0, agility=5.0, armor=0.0)
    result, new_hp = game.player_skill_attack(stats, monster, {'damage': 10}, FakeRng(0.0))
    assert result.hit is True
    assert result.damage == 20     # 10 × (1 + 100×0.01)
    assert new_hp == 30


def test_should_spawn_guardian_not_frontier():
    assert game.should_spawn_guardian(0, False, FakeRng(0.0)) is False


def test_should_spawn_guardian_pity_guaranteed():
    assert game.should_spawn_guardian(15, True, FakeRng(1.0)) is True
    assert game.should_spawn_guardian(20, True, FakeRng(1.0)) is True


def test_should_spawn_guardian_natural_chance():
    assert game.should_spawn_guardian(0, True, FakeRng(0.05)) is True    # 0.05 < 0.10
    assert game.should_spawn_guardian(0, True, FakeRng(0.50)) is False   # 0.50 >= 0.10


class RecordingRng:
    '''random возвращает заданное значение; choices запоминает переданный пул.'''
    def __init__(self, roll_value):
        self.roll_value = roll_value
        self.population = None

    def random(self):
        return self.roll_value

    def choices(self, population, weights=None, k=1):
        self.population = population
        return [population[0]]


def test_action_delay():
    assert game.action_delay(100) == 2
    assert game.action_delay(60) == 2
    assert game.action_delay(59) == 5
    assert game.action_delay(30) == 5
    assert game.action_delay(29) == 25
    assert game.action_delay(1) == 25
    assert game.action_delay(0) == 90


def test_roll_loot_no_drop():
    assert game.roll_loot('brute', 1, rng=FakeRng(0.9)) is None   # 0.9 >= 0.4


def test_roll_loot_returns_item():
    key = game.roll_loot('brute', 2, rng=FakeRng(0.0, chosen='sword_t1'))
    assert key == 'sword_t1'


def test_roll_loot_guardian_always_drops():
    key = game.roll_loot('guardian', 2, guardian=True, rng=FakeRng(0.99, chosen='potion_hp'))
    assert key == 'potion_hp'


def test_roll_loot_filters_tier2_on_floor1():
    rng = RecordingRng(0.0)
    game.roll_loot('brute', 1, rng=rng)
    assert 'sword_t2' not in rng.population
    assert 'body_t2' not in rng.population
    assert 'sword_t1' in rng.population


def test_roll_loot_unknown_archetype():
    assert game.roll_loot('unknown', 1, rng=FakeRng(0.0)) is None


def test_should_spawn_guardian_below_pity():
    assert game.should_spawn_guardian(14, True, FakeRng(0.5)) is False


def test_beast_core_reward_scales_every_ten_floors():
    assert [game.beast_core_reward(floor) for floor in (1, 9, 10, 19, 20, 29, 30)] == [
        1, 1, 2, 2, 3, 3, 4,
    ]
