import pytest

from app.domain import combat


def test_hit_chance_equal():
    assert combat.hit_chance(5, 5) == 0.75


def test_hit_chance_clamped():
    assert combat.hit_chance(100, 0) == 0.95   # верхний предел
    assert combat.hit_chance(0, 100) == 0.30   # нижний предел


def test_mitigation_zero_armor():
    assert combat.mitigation(0, 0) == 0.0


def test_mitigation_100_armor():
    assert combat.mitigation(100, 0) == 0.5    # 100 / (100 + 100)


def test_penetration_reduces_armor():
    assert combat.mitigation(100, 50) == 50 / 150


def test_damage_after_mitigation():
    assert combat.damage_after_mitigation(10, 0, 0) == 10.0
    assert combat.damage_after_mitigation(10, 100, 0) == 5.0   # −50%


def test_crit_chance():
    assert combat.crit_chance(5) == 0.10


def test_escape_chance():
    assert combat.escape_chance(5, 5) == 0.5
    assert combat.escape_chance(100, 0) == 0.8   # верхний предел


def test_max_hp_with_hp_bonus():
    assert combat.max_hp(2, 0, 0) == 30     # 20 + 2*5
    assert combat.max_hp(2, 0, 50) == 45    # 30 * 1.5


def test_skill_power_multiplier():
    assert combat.skill_power_multiplier(0) == 1.0
    assert combat.skill_power_multiplier(100) == 2.0
    assert combat.skill_power_multiplier(5) == pytest.approx(1.05)