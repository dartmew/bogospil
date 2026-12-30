import json
from types import SimpleNamespace

from app.adapters.vkbot.handlers import city
from app.adapters.vkbot.keyboards import alchemy_keyboard, guild_keyboard, skill_slots_keyboard, trade_row_keyboard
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


def test_guild_menu_has_only_ring_and_slots_entry():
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
    assert 'Пассивные слоты: 2' in text
    assert 'Слоты техник' in text
    assert 'Зелье концентрации' not in text
    payload = json.loads(guild_keyboard())
    labels = [button['action']['label'] for row in payload['buttons'] for button in row]
    assert 'Расширить кольцо' in labels
    assert 'Слоты техник' in labels
    assert 'Открыть второй слот' not in labels
    assert 'Добавить пассивный слот' not in labels
    assert 'Зелье концентрации' not in labels
    assert 'В Квартал сект' in labels


def test_skill_slots_screen_shows_both_purchases_and_hides_active_when_opened():
    view = GuildView(SimpleNamespace(), active_slots=1, passive_slots=2, next_passive_slot_price=25000)
    text = city._skill_slots_text(view)
    assert 'Активные слоты: 1 / 3' in text
    assert 'Второй слот активного навыка — 25000 🪙' in text
    assert 'Пассивные слоты: 2' in text
    assert 'Следующий пассивный слот — 25000 🪙 (без лимита)' in text
    labels = [button['action']['label'] for row in json.loads(skill_slots_keyboard(True))['buttons'] for button in row]
    assert labels == ['Открыть второй слот', 'Добавить пассивный слот', 'Назад в Зал Секты']

    opened = GuildView(SimpleNamespace(), active_slots=2, passive_slots=3, next_passive_slot_price=50000)
    text = city._skill_slots_text(opened)
    assert 'Активные слоты: 2 / 3' in text
    assert 'Второй слот открыт; третий пока недоступен' in text
    assert 'Второй слот активного навыка —' not in text
    assert 'Следующий пассивный слот — 50000 🪙' in text
    labels = [button['action']['label'] for row in json.loads(skill_slots_keyboard(False))['buttons'] for button in row]
    assert labels == ['Добавить пассивный слот', 'Назад в Зал Секты']


def test_skill_slots_back_button_returns_to_guild():
    labels = [button['action']['label'] for row in json.loads(skill_slots_keyboard(True))['buttons'] for button in row]
    assert 'Назад в Зал Секты' in labels
    assert 'Назад в Зал Секты' in city.GUILD_MENU_TEXTS


def test_alchemy_hall_contains_four_stat_potions_and_core_smelting():
    player = SimpleNamespace(
        reputation=300, gold=1234, strength_purchases=0, agility_purchases=0,
        endurance_purchases=0, concentration_purchases=0,
    )
    text = city._alchemy_text(player, 12)
    assert 'Зал алхимии' in text
    assert 'Репутация: 300' in text
    assert 'Золото: 1234' in text
    for name in ('силы', 'ловкости', 'выносливости', 'концентрации'):
        assert f'Зелье {name} — 50 ⭐ + 500 🪙' in text
    assert 'Алхимическая печь' in text
    assert 'Ядер зверя: 12' in text
    assert 'Переплавка: 50 ядер' in text
    labels = [button['action']['label'] for row in json.loads(alchemy_keyboard(True))['buttons'] for button in row]
    for name in ('Зелье силы', 'Зелье ловкости', 'Зелье выносливости', 'Зелье концентрации'):
        assert name in labels
    assert 'Переплавить 50 ядер' in labels
    assert 'В Торговый ряд' in labels
    labels_without_cores = [button['action']['label'] for row in json.loads(alchemy_keyboard(False))['buttons'] for button in row]
    assert 'Зелье концентрации' in labels_without_cores
    assert 'Переплавить 50 ядер' not in labels_without_cores
    trade_labels = [button['action']['label'] for row in json.loads(trade_row_keyboard())['buttons'] for button in row]
    assert 'Зал алхимии' in trade_labels
    assert 'Алхимическая печь' not in trade_labels
