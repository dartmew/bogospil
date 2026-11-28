from app.application import game
from app.domain.engine import monster_to_combatant
from app.domain.events import AttackEvent, ChestEvent, LabyrinthEvent, ThiefEvent
from app.domain.monster import Monster
from app.infrastructure.models import Player, Archetype


class FakeRng:
    '''random/uniform берут значения из очереди; choices — заданный результат.'''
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


def make_player() -> Player:
    return Player(
        vk_id=1,
        max_floor=1, current_floor=1,
        strength=5, agility=5, endurance=5, luck=5, accuracy=5, concentration=5,
        hp=45, satiety=100,
        gold=0, reputation=0, trophies=0,
        trauma_count=0,
    )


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
    player, monster = make_player(), make_monster()
    result = game.player_attack(player, monster, FakeRng(0.0, 0.5, 0.9))
    assert result.hit is True
    assert monster.hp < 40


def test_monster_attack_deals_damage():
    player, monster = make_player(), make_monster()
    result = game.monster_attack(player, monster, FakeRng(0.0, 0.5, 0.9))
    assert result.hit is True
    assert player.hp < 45


def test_try_flee_success():
    player, monster = make_player(), make_monster()
    assert game.try_flee(player, monster, FakeRng(0.0)) is True

def test_resolve_chest_found():
    player = make_player()          # gold=0
    event = ChestEvent()
    rng = FakeRng(0.0, 0.5)         # 0.0 < 0.5 → нашёл; 0.5 → 10 + 20 = 30 золота
    result = game.resolve_event(player, event, rng=rng)
    assert result.gold_delta > 0
    assert player.gold == result.gold_delta


def test_resolve_thief_steals():
    player = make_player()
    player.gold = 100
    event = ThiefEvent()
    rng = FakeRng(0.9)              # 0.9 >= 0.5 → не догнал, украл 10%
    result = game.resolve_event(player, event, option_index=0, rng=rng)
    assert result.gold_delta == -10
    assert player.gold == 90


def test_resolve_labyrinth_trap():
    player = make_player()          # hp=45
    event = LabyrinthEvent()
    rng = FakeRng(0.99)             # correct = int(0.99*3) = 2; option_index=0 → ловушка
    result = game.resolve_event(player, event, option_index=0, rng=rng)
    assert result.hp_delta == -10
    assert player.hp == 35


def test_start_battle_generates_monster():
    player, archetype = make_player(), make_archetype()
    monster = game.start_battle(player, [archetype], FakeRng())
    assert monster.name == 'Громила'
    assert monster.hp > 0
    assert monster.max_hp == monster.hp
