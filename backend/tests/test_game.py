from app.application import game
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
    m = Monster(name='Громила', floor=1, hp=40, max_hp=40, damage=6.0,
                armor=3.0, agility=5.0, accuracy=5.0)
    return monster_to_combatant(m)


def make_archetype() -> Archetype:
    return Archetype(key='brute', name='Громила', hp_mod=1.5, damage_mod=1.3,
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
    rng = FakeRng(0.0, 0.5)       # 0.0 < 0.5 → нашёл
    result, new_gold, new_hp = game.resolve_event(stats, 0, event, rng=rng)
    assert result.gold_delta > 0
    assert new_gold == result.gold_delta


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
    assert monster.name == 'Громила'
    assert monster.hp > 0
    assert monster.max_hp == monster.hp


def test_start_guardian_battle():
    monster = game.start_guardian_battle(1)
    assert monster.is_guardian is True
    assert monster.hp > 0
    assert monster.name.startswith('Хранитель')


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
