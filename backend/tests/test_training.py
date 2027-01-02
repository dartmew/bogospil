from types import SimpleNamespace

from app.application import players
from app.application.economy import (
    PERMANENT_STAT_FIELDS, REPUTATION_STAT_FIELDS, stat_potion_prices,
)
from app.application.training import (
    TRAINING_BATTLE_CAP, TRAINING_STATS, floor_growth_multiplier, training_threshold,
)


def test_training_floor_multiplier_uses_player_level():
    assert floor_growth_multiplier(10, 10) == 1.0
    assert floor_growth_multiplier(9, 10) == 0.5
    assert floor_growth_multiplier(8, 10) == 0.25
    assert floor_growth_multiplier(7, 10) == 0.0


def test_training_threshold_grows_with_stat():
    assert training_threshold(5) == 60
    assert training_threshold(6) == 100
    assert training_threshold(7) == 140


def test_training_covers_strength_agility_endurance_concentration():
    assert TRAINING_STATS == ('strength', 'agility', 'endurance', 'concentration')
    assert TRAINING_BATTLE_CAP == 8.0


def test_permanent_stat_items_raise_all_four_core_stats():
    assert PERMANENT_STAT_FIELDS == ('strength', 'agility', 'endurance', 'concentration')


def test_reputation_potions_now_include_concentration():
    assert REPUTATION_STAT_FIELDS == ('strength', 'agility', 'endurance', 'concentration')


def test_stat_potion_gold_surcharge_matches_reputation_ladder():
    assert [stat_potion_prices(purchases) for purchases in range(3)] == [
        (50, 500), (100, 1000), (150, 1500),
    ]


def test_death_can_take_concentration(monkeypatch):
    player = SimpleNamespace(
        concentration=6, strength=5, agility=5, endurance=5,
        trauma_count=0, hp=10,
    )
    monkeypatch.setattr(players.random, 'random', lambda: 0.0)
    monkeypatch.setattr(players.random, 'choice', lambda seq: 'concentration')

    lost = players.apply_death_penalty(player)

    assert lost == 'Концентрацию'
    assert player.concentration == 5
    assert player.trauma_count == 1
