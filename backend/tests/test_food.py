import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.adapters.vkbot.keyboards import tavern_keyboard
from app.application.food import (
    FOOD_BY_KEY, FOOD_OFFERS, FOOD_BUFF_BONUS, active_food_buff, food_bonus_for,
    food_cooldown_remaining, format_duration,
)


NOW = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)


def test_food_menu_has_five_approved_dishes():
    assert [(offer.name, offer.price) for offer in FOOD_OFFERS] == [
        ('Простое блюдо', 15),
        ('Бычье сердце с гарниром', 150),
        ('Перепелка в горшочке', 150),
        ('Медвежья печень жареная', 150),
        ('Жареный тофу', 150),
    ]
    assert FOOD_BY_KEY['simple_meal'].stat is None
    assert {key: FOOD_BY_KEY[key].stat for key in ('bull_heart', 'quail_pot', 'bear_liver', 'fried_tofu')} == {
        'bull_heart': 'strength',
        'quail_pot': 'agility',
        'bear_liver': 'endurance',
        'fried_tofu': 'concentration',
    }
    assert all(offer.bonus == FOOD_BUFF_BONUS == 3 for offer in FOOD_OFFERS if offer.special)


def test_active_food_buff_reports_remaining_time():
    player = SimpleNamespace(
        food_buff_stat='strength',
        food_buff_until=NOW + timedelta(seconds=61),
        food_cooldown_until=NOW + timedelta(minutes=5),
    )
    buff = active_food_buff(player, NOW)
    assert buff is not None
    assert buff.name == 'Бычье сердце с гарниром'
    assert buff.stat_label == 'Сила'
    assert buff.bonus == 3
    assert buff.remaining_seconds == 61
    assert food_bonus_for(player, 'strength', NOW) == 3
    assert food_bonus_for(player, 'agility', NOW) == 0
    assert food_cooldown_remaining(player, NOW) == 300


def test_expired_buff_is_ignored_even_if_old_fields_remain():
    player = SimpleNamespace(
        food_buff_stat='agility',
        food_buff_until=NOW,
        food_cooldown_until=NOW - timedelta(seconds=1),
    )
    assert active_food_buff(player, NOW) is None
    assert food_bonus_for(player, 'agility', NOW) == 0
    assert food_cooldown_remaining(player, NOW) == 0


def test_duration_format_for_bot_messages():
    assert format_duration(5400) == '1 ч 30 мин'
    assert format_duration(61) == '1 мин 1 сек'
    assert format_duration(9) == '9 сек'


def test_tavern_keyboard_lists_all_five_dishes_and_exit():
    payload = json.loads(tavern_keyboard())
    labels = [button['action']['label'] for row in payload['buttons'] for button in row]
    assert {offer.name for offer in FOOD_OFFERS} <= set(labels)
    assert 'В город' in labels
