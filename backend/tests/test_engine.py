from app.domain import engine
from app.domain.monster import Monster
from app.infrastructure.models import Player


class FakeRng:
    '''Возвращает заранее заданные значения - для детерминированных тестов.'''
    def __init__(self, *values):
        self.values = list(values)
        self.i = 0

    def random(self):
        v = self.values[self.i]
        self.i += 1
        return v

    def uniform(self, a, b):
        v = self.values[self.i]
        self.i += 1
        return a + v * (b - a)


def make_monster() -> Monster:
    return Monster(name='Громила', floor=1, hp=40, max_hp=40, damage=6.0,
                   armor=3.0, agility=5.0, accuracy=5.0)


def test_monster_to_combatant():
    c = engine.monster_to_combatant(make_monster())
    assert c.name == 'Громила'
    assert c.hp == 40
    assert c.penetration == 0.0


def test_roll_attack_hit():
    player = engine.Combatant(name='Игрок', hp=45, max_hp=45, damage=10.0,
                              accuracy=100.0, agility=5.0, armor=0.0, luck=0.0)
    monster = engine.monster_to_combatant(make_monster())
    rng = FakeRng(0.0, 0.5, 0.9)   # hit, разброс 0.5, без крита
    result = engine.roll_attack(player, monster, rng)
    assert result.hit is True
    assert result.crit is False
    assert result.damage > 0


def test_roll_attack_miss():
    player = engine.Combatant(name='Игрок', hp=45, max_hp=45, damage=10.0,
                              accuracy=0.0, agility=5.0, armor=0.0, luck=0.0)
    monster = engine.monster_to_combatant(make_monster())
    rng = FakeRng(1.0)             # промах (1.0 >= шанс попадания)
    result = engine.roll_attack(player, monster, rng)
    assert result.hit is False
    assert result.damage == 0


def test_player_to_combatant():
    player = Player(vk_id=1, strength=5, agility=5, endurance=5, luck=5,
                    accuracy=5, concentration=5, hp=45, trauma_count=0)
    c = engine.player_to_combatant(player, weapon_damage=5.0, weapon_penetration=1.0, armor=3.0)
    assert c.hp == 45
    assert c.max_hp == 45
    assert c.damage == 15.0     # 5*2 + 5
    assert c.armor == 3.0
    assert c.penetration == 1.0
