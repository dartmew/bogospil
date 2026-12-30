import json
from types import SimpleNamespace

from app.adapters.vkbot.handlers import city
from app.adapters.vkbot.keyboards import guild_keyboard
from app.application.inventory import (
    INVENTORY_CAPACITY, RING_UPGRADE_CAPACITY_BONUS, next_ring_upgrade_price,
    ring_capacity, ring_capacity_from_upgrades,
)
from app.application.economy import GuildView


def test_ring_capacity_starts_at_ten_and_adds_six_per_upgrade():
    assert INVENTORY_CAPACITY == 10
    assert RING_UPGRADE_CAPACITY_BONUS == 6
    assert ring_capacity_from_upgrades(0) == 10
    assert ring_capacity_from_upgrades(1) == 16
    assert ring_capacity_from_upgrades(2) == 22
    assert ring_capacity(SimpleNamespace(ring_upgrades=3)) == 28


def test_ring_upgrade_price_doubles_each_time():
    prices = [next_ring_upgrade_price(SimpleNamespace(ring_upgrades=n)) for n in range(6)]
    assert prices == [5000, 10000, 20000, 40000, 80000, 160000]


def test_guild_menu_shows_ring_capacity_price_and_upgrade_button():
    player = SimpleNamespace(
        ring_upgrades=1,
        reputation=300,
        gold=1234,
        strength_purchases=0,
        agility_purchases=0,
        endurance_purchases=0,
        concentration_purchases=0,
    )
    text = city._guild_text(GuildView(player, active_slots=1, passive_slots=2, next_passive_slot_price=25000))
    assert 'Пространственное кольцо: 16 ячеек' in text
    assert 'Расширение до 22 ячеек — 10000 🪙' in text
    assert 'Активные слоты: 1 / 3' in text
    assert 'Второй слот активного навыка — 25000 🪙' in text
    assert 'Пассивные слоты: 2' in text
    assert 'Следующий слот — 25000 🪙' in text
    assert 'Зелье концентрации — 50 ⭐' in text
    payload = json.loads(guild_keyboard())
    labels = [button['action']['label'] for row in payload['buttons'] for button in row]
    assert 'Расширить кольцо' in labels
    assert 'Открыть второй слот' in labels
    assert 'Добавить пассивный слот' in labels
    assert 'Зелье концентрации' in labels
    assert 'В Квартал сект' in labels
